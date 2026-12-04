import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("savedTitle") };
}

export default async function PasswordSavedPage() {
  const t = await getTranslations("auth");
  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("savedTitle")}</h1>
        <p>{t("savedText")}</p>
        <Link className="btn" href="/accounts/login/">
          {t("signIn")}
        </Link>
      </div>
    </section>
  );
}
