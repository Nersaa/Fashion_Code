"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { post } from "@/lib/client";
import type { TelegramStatus } from "@/lib/types";

import { Errors } from "./forms";

/** The way into the closed channel: opens our bot with a one-time code, and the bot sends
 *  a personal invite that lets in only this member's Telegram account. */
export function TelegramAccess({ status }: { status: TelegramStatus }) {
  const t = useTranslations("telegram");
  const common = useTranslations("common");
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!status.enabled) {
    return <p className="muted">{t("soon")}</p>;
  }

  return (
    <div className="telegram">
      <p>{status.in_channel ? t("inChannel") : t("lead")}</p>
      {status.username ? <p className="muted small">{t("linkedAs", { username: status.username })}</p> : null}
      <div className="form-inline">
        <button
          type="button"
          className={status.in_channel ? "btn btn--line" : "btn"}
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            setError(null);
            const result = await post<{ url: string }>("telegram/link/", {}, locale);
            setBusy(false);
            if (result.ok) {
              window.location.assign(result.data.url);
              return;
            }
            setError(result.detail ?? common("error"));
          }}
        >
          {status.in_channel ? t("again") : t("button")}
        </button>
        <Errors messages={error ? [error] : undefined} />
      </div>
      <p className="muted small">{t("note")}</p>
    </div>
  );
}
