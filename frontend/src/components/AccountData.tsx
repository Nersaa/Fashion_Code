"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { post } from "@/lib/client";

import { Errors } from "./forms";

/** "Your data": a copy of everything the site keeps, and deleting the account (with the password,
 * after saying what happens). What the privacy policy promises. */
export function AccountData({ canDelete }: { canDelete: boolean }) {
  const t = useTranslations("account");
  const common = useTranslations("common");
  const locale = useLocale();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [deleted, setDeleted] = useState(false);

  if (deleted) {
    return (
      <div className="patch" role="status">
        <p className="patch__title">{t("deletedTitle")}</p>
        <p>{t("deletedText")}</p>
        <a className="btn btn--sm" href={`/${locale}/`}>
          {common("backHome")}
        </a>
      </div>
    );
  }

  return (
    <section className="account-data" aria-labelledby="account-data-title">
      <h2 className="h3" id="account-data-title">
        {t("dataTitle")}
      </h2>
      <p className="muted small">{t("dataLead")}</p>
      <div className="actions">
        <a className="btn btn--line btn--sm" href="/api/account/export/" download>
          {t("download")}
        </a>
        {canDelete && !asking ? (
          <button type="button" className="btn btn--danger-line btn--sm" onClick={() => setAsking(true)}>
            {t("delete")}
          </button>
        ) : null}
      </div>
      {!canDelete ? <p className="muted small">{t("deleteStaff")}</p> : null}

      {asking ? (
        <form
          className="form danger-zone"
          noValidate
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            const password = (event.currentTarget.elements.namedItem("password") as HTMLInputElement).value;
            const result = await post("account/delete/", { password }, locale);
            if (result.ok) {
              setDeleted(true);
              return;
            }
            setBusy(false);
            const messages = [...(result.errors.password ?? []), ...(result.detail ? [result.detail] : [])];
            setErrors(messages.length ? messages : [common("error")]);
          }}
        >
          <p className="patch__title">{t("deleteTitle")}</p>
          <ul className="danger-zone__list">
            <li>{t("deleteAccess")}</li>
            <li>{t("deleteData")}</li>
            <li>{t("deletePayments")}</li>
            <li>{t("deleteFinal")}</li>
          </ul>
          <div className={`field${errors.length ? " has-error" : ""}`}>
            <label htmlFor="id_delete_password">{t("deletePassword")}</label>
            <input
              id="id_delete_password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              aria-invalid={errors.length ? true : undefined}
            />
            <Errors messages={errors.length ? errors : undefined} />
          </div>
          <div className="actions">
            <button type="submit" className="btn btn--danger btn--sm" disabled={busy}>
              {t("deleteYes")}
            </button>
            <button
              type="button"
              className="btn btn--line btn--sm"
              disabled={busy}
              onClick={() => {
                setAsking(false);
                setErrors([]);
              }}
            >
              {t("deleteNo")}
            </button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
