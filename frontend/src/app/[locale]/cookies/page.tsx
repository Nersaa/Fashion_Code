import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("legal.cookies");
  return { title: t("title") };
}

export default async function CookiesPage() {
  const t = await getTranslations("legal.cookies");
  return (
    <section className="section">
      <div className="wrap narrow prose">
        <h1 className="h1">{t("title")}</h1>
        <p className="lead">{t("lead")}</p>
        <h2 className="h3">{t("which")}</h2>
        <ul>
          <li>
            <strong>NEXT_LOCALE</strong>: {t("language")}
          </li>
          <li>
            <strong>csrftoken</strong>: {t("csrf")}
          </li>
          <li>
            <strong>sessionid</strong>: {t("session")}
          </li>
        </ul>
        <p>{t("later")}</p>
      </div>
    </section>
  );
}
