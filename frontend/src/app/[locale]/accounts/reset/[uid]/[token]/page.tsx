import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ExpiredLink, NewPasswordForm } from "@/components/AuthForms";
import { apiGet } from "@/lib/api";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  // The address holds the reset token: never pass it on in the Referer header
  return { title: t("newPasswordTitle"), referrer: "no-referrer" };
}

export default async function PasswordResetConfirmPage({ params }: PageProps<"/[locale]/accounts/reset/[uid]/[token]">) {
  const { uid, token } = await params;
  const { valid } = await apiGet<{ valid: boolean }>("auth/password-reset/check/", { uid, token });
  return (
    <section className="section">
      <div className="wrap narrow">{valid ? <NewPasswordForm uid={uid} token={token} /> : <ExpiredLink />}</div>
    </section>
  );
}
