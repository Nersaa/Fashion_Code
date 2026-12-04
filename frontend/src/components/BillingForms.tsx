"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { post } from "@/lib/client";

import { CheckField, Errors } from "./forms";

type Answer = { ok: boolean; errors: Record<string, string[]>; detail?: string };

/** Sends the buyer to Stripe. The consent box is the legal text Django gives for this product. */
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
      <p className="muted small">{t("stripeNote")}</p>
    </form>
  );
}

/** Opens the Stripe page where members change their card, cancel and download receipts. */
export function PortalButton({ label }: { label: string }) {
  const common = useTranslations("common");
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="form-inline">
      <button
        type="button"
        className="btn btn--line"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          const result = await post<{ url: string }>("account/portal/", {}, locale);
          if (result.ok) {
            window.location.assign(result.data.url);
            return;
          }
          setBusy(false);
          setError(result.detail ?? common("error"));
        }}
      >
        {label}
      </button>
      <Errors messages={error ? [error] : undefined} />
    </div>
  );
}
