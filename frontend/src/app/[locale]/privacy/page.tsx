import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("legal.privacy");
  return { title: t("title") };
}

export default async function PrivacyPage() {
  const t = await getTranslations("legal.privacy");
  return (
    <section className="section">
      <div className="wrap narrow prose">
        <h1 className="h1">{t("title")}</h1>
        <div className="patch">
          <p>{t("draft")}</p>
        </div>
        <h2 className="h3">{t("stores")}</h2>
        <ul>
          <li>{t("email")}</li>
          <li>{t("history")}</li>
          <li>{t("telegram")}</li>
          <li>{t("clicks")}</li>
        </ul>
        <h2 className="h3">{t("notStores")}</h2>
        <p>{t("cards")}</p>
        <h2 className="h3">{t("who")}</h2>
        <p>{t("whoText")}</p>
      </div>
    </section>
  );
}
