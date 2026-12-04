import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("sentTitle") };
}

export default async function PasswordResetSentPage() {
  const t = await getTranslations("auth");
  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("sentTitle")}</h1>
        <p>{t("sentText")}</p>
        <Link className="btn btn--line" href="/accounts/login/">
          {t("backToSignIn")}
        </Link>
      </div>
    </section>
  );
}
