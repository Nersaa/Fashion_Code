"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/navigation";
import { post } from "@/lib/client";
import { type Country, splitPhone } from "@/lib/phone";
import type { ContactMethod } from "@/lib/types";

import { CheckField, Errors, formValues } from "./forms";

type Answer = { ok: boolean; errors: Record<string, string[]>; detail?: string };

type PhoneCountries = { first: Country[]; rest: Country[] };

type CheckoutProps = {
  slug: string;
  consentLabel: string;
  loginUrl: string;
  /** Services ask where the stylist should write (the countries are for a phone number); `contact` fills it in */
  countries?: PhoneCountries;
  contact?: { method: ContactMethod; value: string } | null;
};

/** Sends the buyer to mono's payment page. The consent box is the legal text Django gives for this product. */
export function CheckoutForm({ slug, consentLabel, loginUrl, countries, contact = null }: CheckoutProps) {
  const t = useTranslations("checkout");
  const common = useTranslations("common");
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<Answer | null>(null);

  return (
    <form
      method="post"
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
      {countries ? (
        <ContactField initial={contact} countries={countries} errors={answer?.errors} />
      ) : null}
      <CheckField name="consent" label={<ConsentText text={consentLabel} />} errors={answer?.errors.consent} />
      <button type="submit" className="btn btn--block" disabled={busy}>
        {t("continue")}
      </button>
      <p className="muted small">{t("payNote")}</p>
    </form>
  );
}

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

/** Where the stylist writes after payment: a messenger, then a username or a phone number with its country. */
function ContactField({
  initial,
  countries,
  errors,
}: {
  initial: { method: ContactMethod; value: string } | null;
  countries: PhoneCountries;
  errors?: Record<string, string[]>;
}) {
  const t = useTranslations("checkout");
  const all = [...countries.first, ...countries.rest];
  const saved = splitPhone(initial?.value ?? "", all);
  const [method, setMethod] = useState<ContactMethod>(initial?.method ?? "telegram");
  const [picked, setPicked] = useState<"name" | "phone" | null>(initial ? (saved ? "phone" : "name") : null);
  const [name, setName] = useState(saved ? "" : (initial?.value ?? ""));
  const [number, setNumber] = useState(saved?.number ?? "");
  const [country, setCountry] = useState(saved?.country ?? countries.first[0]);
  // People in WhatsApp know each other by number, in Telegram by username
  const kind = picked ?? (method === "whatsapp" ? "phone" : "name");
  const fieldErrors = [...(errors?.contact_method ?? []), ...(errors?.contact ?? [])];

  function edit(text: string) {
    // A full number, pasted or filled in by the browser, picks its country itself
    const full = splitPhone(text, all);
    if (full) {
      setPicked("phone");
      setNumber(full.number);
      if (full.country.code !== country.code) setCountry(full.country);
    } else if (kind === "phone") {
      setNumber(text);
    } else {
      setName(text);
    }
  }

  const options = (list: Country[]) =>
    list.map((item) => (
      <option key={item.id} value={item.id}>
        {item.name} +{item.code}
      </option>
    ));

  return (
    <fieldset className={`field contact${fieldErrors.length ? " has-error" : ""}`}>
      <legend>{t("contactTitle")}</legend>
      <p className="help">{t("contactLead")}</p>
      <div className="contact__methods" role="radiogroup" aria-label={t("contactTitle")}>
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
      <div className="contact__kinds" role="radiogroup" aria-label={t(method)}>
        {(["name", "phone"] as const).map((item) => (
          <label key={item} className={`contact__kind${kind === item ? " is-on" : ""}`}>
            <input
              type="radio"
              name="contact_kind"
              value={item}
              checked={kind === item}
              onChange={() => setPicked(item)}
            />
            {t(item === "name" ? "contactName" : "contactPhone")}
          </label>
        ))}
      </div>
      <div className="contact__row">
        {kind === "phone" ? (
          <div className="contact__country">
            <span aria-hidden="true">
              {country.id} +{country.code}
            </span>
            <select
              aria-label={t("contactCountry")}
              value={country.id}
              onChange={(event) => setCountry(all.find(({ id }) => id === event.target.value)!)}
            >
              {options(countries.first)}
              <hr />
              {options(countries.rest)}
            </select>
            <input type="hidden" name="contact_code" value={country.code} />
          </div>
        ) : null}
        <input
          key="contact"
          id="id_contact"
          name="contact"
          type="text"
          inputMode={kind === "phone" ? "tel" : "text"}
          autoComplete={kind === "phone" ? "tel" : "off"}
          autoCapitalize="none"
          spellCheck={false}
          maxLength={64}
          required
          value={kind === "phone" ? number : name}
          onChange={(event) => edit(event.target.value)}
          placeholder={kind === "name" ? "@username" : country.id === "UA" ? "67 123 45 67" : undefined}
          aria-label={t(kind === "name" ? "contactName" : "contactPhone")}
          aria-invalid={fieldErrors.length ? true : undefined}
        />
      </div>
      <Errors messages={fieldErrors.length ? fieldErrors : undefined} />
    </fieldset>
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
