"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/navigation";
import { type FieldErrors, post } from "@/lib/client";

import { Field, FormErrors, formValues } from "./forms";

/** Shown until the address is confirmed: receipts and new-password links go there. Nothing is
 * locked meanwhile. Sends the link again or, after a typo at sign-up, to the corrected address. */
export function EmailNotice({ email }: { email: string }) {
  const t = useTranslations("emailCheck");
  const auth = useTranslations("auth");
  const common = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [detail, setDetail] = useState<string>();

  async function send(body: Record<string, unknown>) {
    setBusy(true);
    setSentTo(null);
    const result = await post<{ email: string }>("auth/confirm-email/send/", body, locale);
    setBusy(false);
    setErrors(result.ok ? {} : result.errors);
    if (result.ok) {
      setSentTo(result.data.email);
      setEditing(false);
      setDetail(undefined);
      router.refresh(); // the page shows the corrected address
    } else if (result.code === "already_confirmed") {
      router.refresh(); // confirmed in another tab: the notice goes away
    } else {
      setDetail(result.detail ?? (Object.keys(result.errors).length ? undefined : common("error")));
    }
  }

  function open(form: boolean) {
    setEditing(form);
    setErrors({});
    setDetail(undefined);
    setSentTo(null);
  }

  return (
    <section className="patch email-notice" aria-label={t("title")}>
      <p className="patch__title">{t("title")}</p>
      <p>{t("text", { email })}</p>
      {sentTo ? <p role="status">{t("sent", { email: sentTo })}</p> : null}
      <FormErrors errors={editing ? {} : errors} detail={detail} />
      {editing ? (
        <form
          method="post"
          className="form"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void send(formValues(event.currentTarget));
          }}
        >
          <Field name="email" type="email" label={t("newEmail")} autoComplete="email" errors={errors.email} autoFocus />
          <Field
            name="password"
            type="password"
            label={auth("password")}
            autoComplete="current-password"
            errors={errors.password}
          />
          <div className="actions">
            <button type="submit" className="btn btn--sm" disabled={busy}>
              {t("save")}
            </button>
            <button type="button" className="btn btn--line btn--sm" disabled={busy} onClick={() => open(false)}>
              {t("cancel")}
            </button>
          </div>
        </form>
      ) : (
        <div className="actions">
          <button type="button" className="btn btn--sm" disabled={busy} onClick={() => void send({})}>
            {t("again")}
          </button>
          <button type="button" className="btn btn--line btn--sm" disabled={busy} onClick={() => open(true)}>
            {t("change")}
          </button>
        </div>
      )}
    </section>
  );
}

/** The page the link from the email opens. Confirms from the browser, not while the page is being
 * built: mail services open links in advance to check them. */
export function ConfirmEmail({ uid, token }: { uid: string; token: string }) {
  const t = useTranslations("emailCheck");
  const auth = useTranslations("auth");
  const common = useTranslations("common");
  const locale = useLocale();
  const [state, setState] = useState<"checking" | "done" | "expired" | "failed">("checking");

  useEffect(() => {
    let left = false;
    void post("auth/confirm-email/", { uid, token }, locale).then((result) => {
      if (!left) setState(result.ok ? "done" : result.code === "invalid_link" ? "expired" : "failed");
    });
    return () => {
      left = true;
    };
  }, [uid, token, locale]);

  if (state === "checking") return <p role="status">{t("checking")}</p>;
  if (state === "failed") {
    return (
      <p className="error" role="alert">
        {common("error")}
      </p>
    );
  }
  return (
    <>
      <h1 className="h1">{state === "done" ? t("doneTitle") : auth("expiredTitle")}</h1>
      <p>{state === "done" ? t("doneText") : t("expiredText")}</p>
      <Link className="btn" href="/accounts/">
        {auth("toAccount")}
      </Link>
    </>
  );
}
