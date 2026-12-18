"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { post } from "@/lib/client";

import { CheckField, Errors } from "./forms";

type Answer = { ok: boolean; errors: Record<string, string[]>; detail?: string };

/** Sends the buyer to mono's payment page. The consent box is the legal text Django gives for this product. */
export function CheckoutForm({ slug, consentLabel, loginUrl }: { slug: string; consentLabel: string; loginUrl: string }) {
  const t = useTranslations("checkout");
  const common = useTranslations("common");
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<Answer | null>(null);

  return (
    <form
      className="form"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        const consent = (event.currentTarget.elements.namedItem("consent") as HTMLInputElement).checked;
        const result = await post<{ url: string }>(`checkout/${slug}/`, { consent }, locale);
        if (result.ok) {
          window.location.assign(result.data.url);
          return;
        }
        if (result.status === 401) {
          window.location.assign(loginUrl);
          return;
        }
        setBusy(false);
        const known = Object.keys(result.errors).length || result.detail;
        setAnswer({ ok: false, errors: result.errors, detail: known ? result.detail : common("error") });
      }}
    >
      <Errors messages={answer?.detail ? [answer.detail] : undefined} />
      <CheckField name="consent" label={consentLabel} errors={answer?.errors.consent} />
      <button type="submit" className="btn btn--block" disabled={busy}>
        {t("continue")}
      </button>
      <p className="muted small">{t("payNote")}</p>
    </form>
  );
}

/** Stops the monthly mono payments; asks once more before doing it. The channel stays open until `until`. */
export function CancelSubscription({ until }: { until: string }) {
  const t = useTranslations("account");
  const common = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!asking) {
    return (
      <button type="button" className="btn btn--line" onClick={() => setAsking(true)}>
        {t("cancel")}
      </button>
    );
  }
  return (
    <div className="patch">
      <p>{t("cancelConfirm", { date: until })}</p>
      <div className="actions">
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            const result = await post("account/cancel/", {}, locale);
            if (result.ok) {
              setAsking(false);
              router.refresh();
              return;
            }
            setBusy(false);
            setError(result.detail ?? common("error"));
          }}
        >
          {t("cancelYes")}
        </button>
        <button type="button" className="btn btn--line" disabled={busy} onClick={() => setAsking(false)}>
          {t("cancelNo")}
        </button>
      </div>
      <Errors messages={error ? [error] : undefined} />
    </div>
  );
}

/** While mono is still confirming a payment, asks the server again every few seconds (for about two minutes). */
export function RefreshWhilePending({ every = 4000, times = 30 }: { every?: number; times?: number }) {
  const router = useRouter();
  useEffect(() => {
    let left = times;
    const timer = window.setInterval(() => {
      left -= 1;
      if (left <= 0) window.clearInterval(timer);
      router.refresh();
    }, every);
    return () => window.clearInterval(timer);
  }, [router, every, times]);
  return null;
}
