import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";

import { RefreshWhilePending } from "@/components/BillingForms";
import { TelegramAccess } from "@/components/TelegramAccess";
import { Link, redirect } from "@/i18n/navigation";
import { apiGetSignedIn } from "@/lib/api";
import { longDate } from "@/lib/format";
import type { PaymentStatus } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("success");
  return { title: t("title") };
}

// mono sends the buyer here after paying, with ?order=...
export default async function PaymentSuccessPage({ searchParams }: PageProps<"/[locale]/billing/success">) {
  const orderId = ((await searchParams).order as string | undefined) ?? "";
  const [status, t, tg, common, locale] = await Promise.all([
    apiGetSignedIn<PaymentStatus>("payment-status/", { order: orderId }),
    getTranslations("success"),
    getTranslations("telegram"),
    getTranslations("common"),
    getLocale(),
  ]);
  if (!status) {
    const next = `/${locale}/billing/success/${orderId ? `?order=${encodeURIComponent(orderId)}` : ""}`;
    return redirect({ href: { pathname: "/accounts/login/", query: { next } }, locale });
  }

  return (
    <section className="section">
      <div className="wrap narrow">
        {status.paid ? (
          <>
            <h1 className="h1">{t("received")}</h1>
            {status.product?.is_service ? (
              <>
                <p>{t("thanks", { product: status.product.name })}</p>
                {status.booking_url ? (
                  <>
                    <p>{t("pickTimeLead")}</p>
                    <a className="btn" href={status.booking_url} target="_blank" rel="noopener">
                      {t("pickTime")}
                    </a>
                  </>
                ) : (
                  <p>
                    {status.contact
                      ? t("willWriteTo", { contact: status.contact })
                      : t("willWrite", { email: status.email })}
                  </p>
                )}
                {/* Without a contact the buyer passes their Telegram to the stylist through the bot */}
                {status.telegram.orders_enabled && !status.contact ? (
                  <div className="patch">
                    <h2 className="h3">{tg("orderTitle")}</h2>
                    <TelegramAccess status={status.telegram} purpose="order" />
                  </div>
                ) : null}
              </>
            ) : status.product?.opens_style_test ? (
              <>
                <p>
                  {t("thanks", { product: status.product.name })} {t("receipt", { email: status.email })}
                </p>
                <p>{t("testText")}</p>
                <Link className="btn" href="/style-test/">
                  {t("testButton")}
                </Link>
              </>
            ) : status.has_access ? (
              <>
                <p>
                  {status.access_until
                    ? t("openUntil", { date: longDate(status.access_until, locale) })
                    : t("open")}{" "}
                  {t("receipt", { email: status.email })}
                </p>
                <div className="patch">
                  <h2 className="h3">{t("channelTitle")}</h2>
                  <TelegramAccess status={status.telegram} />
                </div>
                <Link className="btn btn--line" href="/">
                  {common("backHome")}
                </Link>
              </>
            ) : null}
          </>
        ) : (
          <>
            <h1 className="h1">{t("processing")}</h1>
            <p>{t("processingText")}</p>
            <RefreshWhilePending />
            <div className="actions">
              <Link
                className="btn"
                href={{ pathname: "/billing/success/", query: orderId ? { order: orderId } : {} }}
              >
                {t("refresh")}
              </Link>
              <Link className="btn btn--line" href="/accounts/">
                {t("goToAccount")}
              </Link>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
