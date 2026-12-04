import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("legal.terms");
  return { title: t("title") };
}

const POINTS = ["seller", "what", "prices", "access", "start", "withdrawal", "rules", "refunds"] as const;

export default async function TermsPage() {
  const t = await getTranslations("legal.terms");
  return (
    <section className="section">
      <div className="wrap narrow prose">
        <h1 className="h1">{t("title")}</h1>
        <div className="patch">
          <p>{t("draft")}</p>
        </div>
        <h2 className="h3">{t("mustCover")}</h2>
        <ul>
          {POINTS.map((key) => (
            <li key={key}>{t(key)}</li>
          ))}
        </ul>
      </div>
    </section>
  );
}
