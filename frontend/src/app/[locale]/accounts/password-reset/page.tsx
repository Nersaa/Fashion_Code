import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ResetRequestForm } from "@/components/AuthForms";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("resetTitle") };
}

export default async function PasswordResetPage() {
  const t = await getTranslations("auth");
  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("resetTitle")}</h1>
        <p className="muted">{t("resetLead")}</p>
        <ResetRequestForm />
      </div>
    </section>
  );
}
