"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { post } from "@/lib/client";
import type { TelegramStatus } from "@/lib/types";

import { Errors } from "./forms";

/** Opens our bot with a one-time code. purpose="channel": the bot sends a personal invite that
 *  lets in only this member's Telegram account. purpose="order": the bot passes the buyer's
 *  Telegram to the stylist, who writes to them there. */
export function TelegramAccess({
  status,
  purpose = "channel",
}: {
  status: TelegramStatus;
  purpose?: "channel" | "order";
}) {
  const t = useTranslations("telegram");
  const common = useTranslations("common");
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const forOrder = purpose === "order";
  if (forOrder ? !status.orders_enabled : !status.enabled) {
    return forOrder ? null : <p className="muted">{t("soon")}</p>;
  }
  const done = forOrder ? status.linked : status.in_channel;

  return (
    <div className="telegram">
      <p>{forOrder ? t("orderLead") : status.in_channel ? t("inChannel") : t("lead")}</p>
      {status.username ? (
        <p className="muted small">{t(forOrder ? "orderLinked" : "linkedAs", { username: status.username })}</p>
      ) : null}
      <div className="form-inline">
        <button
          type="button"
          className={done ? "btn btn--line" : "btn"}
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
          {forOrder ? t("orderButton") : status.in_channel ? t("again") : t("button")}
        </button>
        <Errors messages={error ? [error] : undefined} />
      </div>
      {forOrder ? null : <p className="muted small">{t("note")}</p>}
    </div>
  );
}
