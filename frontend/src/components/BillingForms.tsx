"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/navigation";
import { post } from "@/lib/client";
import type { ContactMethod } from "@/lib/types";

import { CheckField, Errors, formValues } from "./forms";

type Answer = { ok: boolean; errors: Record<string, string[]>; detail?: string };

type CheckoutProps = {
  slug: string;
  consentLabel: string;
  loginUrl: string;
  /** Services ask where the stylist should write; `contact` fills it in */
  needsContact?: boolean;
  contact?: { method: ContactMethod; value: string } | null;
};

/** Sends the buyer to mono's payment page. The consent box is the legal text Django gives for this product. */
export function CheckoutForm({ slug, consentLabel, loginUrl, needsContact = false, contact = null }: CheckoutProps) {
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
        const result = await post<{ url: string }>(`checkout/${slug}/`, formValues(event.currentTarget), locale);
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
      {needsContact ? (
        <ContactField initial={contact} errors={answer?.errors} />
      ) : null}
      <CheckField name="consent" label={<ConsentText text={consentLabel} />} errors={answer?.errors.consent} />
      <button type="submit" className="btn btn--block" disabled={busy}>
        {t("continue")}
      </button>
      <p className="muted small">{t("payNote")}</p>
    </form>
  );
}

/** Stops the monthly mono payments; asks once more before doing it. The channel stays open until `until`. */
const DOCUMENTS = { terms: "/terms/", refunds: "/refunds/", privacy: "/privacy/" } as const;

/** Django marks the document names: "I accept the <terms>public offer</terms>, …". They open in a new
 * tab, so the form stays filled in. */
function ConsentText({ text }: { text: string }) {
  const parts = text.split(/(<(?:terms|refunds|privacy)>.*?<\/(?:terms|refunds|privacy)>)/);
  return (
    <>
      {parts.map((part, i) => {
        const match = /^<(terms|refunds|privacy)>(.*)<\/\1>$/.exec(part);
        if (!match) return part;
        return (
          <Link key={i} href={DOCUMENTS[match[1] as keyof typeof DOCUMENTS]} target="_blank" rel="noopener">
            {match[2]}
          </Link>
        );
      })}
    </>
  );
}

const METHODS: ContactMethod[] = ["telegram", "whatsapp"];

/** Where the stylist writes after payment: a messenger, then a username or a phone number. */
function ContactField({
  initial,
  errors,
}: {
  initial: { method: ContactMethod; value: string } | null;
  errors?: Record<string, string[]>;
}) {
  const t = useTranslations("checkout");
  const [method, setMethod] = useState<ContactMethod>(initial?.method ?? "telegram");
  const fieldErrors = [...(errors?.contact_method ?? []), ...(errors?.contact ?? [])];
  return (
    <fieldset className={`field contact${fieldErrors.length ? " has-error" : ""}`}>
      <legend>{t("contactTitle")}</legend>
      <p className="help">{t("contactLead")}</p>
      <div className="contact__methods" role="radiogroup">
        {METHODS.map((item) => (
          <label key={item} className={`contact__method${method === item ? " is-on" : ""}`}>
            <input
              type="radio"
              name="contact_method"
              value={item}
              checked={method === item}
              onChange={() => setMethod(item)}
            />
            {t(item)}
          </label>
        ))}
      </div>
      <label htmlFor="id_contact" className="contact__label">
        {t(method === "telegram" ? "contactTelegram" : "contactWhatsapp")}
      </label>
      <input
        id="id_contact"
        name="contact"
        type="text"
        inputMode="text"
        autoComplete="tel"
        maxLength={64}
        required
        defaultValue={initial?.value ?? ""}
        placeholder={t("contactPlaceholder")}
        aria-invalid={fieldErrors.length ? true : undefined}
        aria-describedby="id_contact_help"
      />
      <p className="help" id="id_contact_help">
        {t("contactHelp")}
      </p>
      <Errors messages={fieldErrors.length ? fieldErrors : undefined} />
    </fieldset>
  );
}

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
