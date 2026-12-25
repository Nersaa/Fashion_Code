import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";

import { CancelSubscription } from "@/components/BillingForms";
import { DeleteAccount } from "@/components/DeleteAccount";
import { EmailNotice } from "@/components/EmailNotice";
import { SignOutButton } from "@/components/SignOutButton";
import { TelegramAccess } from "@/components/TelegramAccess";
import { Link, redirect } from "@/i18n/navigation";
import { apiGetSignedIn, getSite } from "@/lib/api";
import { longDate, money } from "@/lib/format";
import type { Account } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("account");
  return { title: t("title") };
}

export default async function AccountPage() {
  const [account, site, t, locale] = await Promise.all([
    apiGetSignedIn<Account>("account/"),
    getSite(),
    getTranslations("account"),
    getLocale(),
  ]);
  if (!account) {
    return redirect({ href: { pathname: "/accounts/login/", query: { next: `/${locale}/accounts/` } }, locale });
  }
  const date = (value: string | null) => (value ? longDate(value, locale) : "");

  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("title")}</h1>
        <div className="account-head">
          <p className="muted">{account.email}</p>
          <SignOutButton label={t("signOut")} className="btn btn--line btn--sm" />
        </div>
        {site.user && !site.user.email_confirmed ? <EmailNotice email={account.email} /> : null}

        <div className="patch status">
          {account.has_access ? (
            <>
              <p className="status__title">
                {account.access_until ? t("openUntil", { date: date(account.access_until) }) : t("open")}
              </p>
              <TelegramAccess status={account.telegram} />
            </>
          ) : (
            <>
              <p className="status__title">{t("noSubscription")}</p>
              <Link className="btn btn--sm" href="/#tariffs">
                {t("choosePlan")}
              </Link>
            </>
          )}
        </div>

        {/* With a subscription the channel button above passes the Telegram to the stylist too */}
        {!account.has_access && account.telegram.has_order && account.telegram.orders_enabled ? (
          <div className="patch">
            <TelegramAccess status={account.telegram} purpose="order" />
          </div>
        ) : !account.has_access && account.telegram.bot_enabled ? (
          // No purchase yet: linking lets the member see plans and pay in the bot
          <div className="patch">
            <TelegramAccess status={account.telegram} purpose="bot" />
          </div>
        ) : null}

        {account.style_tests.map((test) => (
          <div className="patch" key={test.id}>
            <p className="patch__title">{test.done ? t("testResult", { result: test.result }) : test.name || t("testPreview")}</p>
            <p>{test.done ? test.name : t("testProgress", { answered: test.answered, total: test.total })}</p>
            <div className="actions">
              <Link className="btn btn--sm" href={{ pathname: "/style-test/", query: { id: test.id } }}>
                {test.done ? t("testOpen") : test.answered ? t("testContinue") : t("testStart")}
              </Link>
            </div>
          </div>
        ))}

        {account.subscriptions.length ? (
          <>
            <h2 className="h3">{t("subscription")}</h2>
            <ul className="rows">
              {account.subscriptions.map((sub, index) => (
                <li key={index}>
                  <span>{sub.name || t("subscription")}</span>
                  <span className="muted">
                    {sub.is_active
                      ? sub.cancel_at_period_end
                        ? t("cancelledUntil", { date: date(sub.current_period_end) })
                        : t("renewsOn", { date: date(sub.current_period_end) })
                      : t("inactive")}
                  </span>
                </li>
              ))}
            </ul>
          </>
        ) : null}

        {account.orders.length ? (
          <>
            <h2 className="h3">{t("purchases")}</h2>
            <ul className="rows">
              {account.orders.map((order, index) => (
                <li key={index}>
                  <span>
                    {order.name}, {money(order.amount, order.currency, locale)}
                  </span>
                  <span className="muted">
                    {order.status_label}
                    {order.paid_at ? `, ${date(order.paid_at)}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </>
        ) : null}

        {account.can_cancel ? (
          <>
            <CancelSubscription until={date(account.access_until)} />
            <p className="muted small">{t("cancelNote")}</p>
          </>
        ) : null}

        {account.can_delete ? <DeleteAccount /> : null}
      </div>
    </section>
  );
}
