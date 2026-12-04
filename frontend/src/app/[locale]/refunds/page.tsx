import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { getSite } from "@/lib/api";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("legal.refunds");
  return { title: t("title") };
}

export default async function RefundsPage() {
  const [t, site] = await Promise.all([getTranslations("legal.refunds"), getSite()]);
  const email = site.profile.email;
  return (
    <section className="section">
      <div className="wrap narrow prose">
        <h1 className="h1">{t("title")}</h1>
        <div className="patch">
          <p>{t("draft")}</p>
        </div>
        <h2 className="h3">{t("subscriptions")}</h2>
        <p>{t("subscriptionsText")}</p>
        <h2 className="h3">{t("services")}</h2>
        <p>{t("servicesText")}</p>
        <h2 className="h3">{t("digital")}</h2>
        <p>{t("digitalText")}</p>
        <h2 className="h3">{t("how")}</h2>
        <p>{email ? t("howEmail", { email }) : t("howNoEmail")}</p>
      </div>
    </section>
  );
}
