import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ConfirmEmail } from "@/components/EmailNotice";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("emailCheck");
  // The address holds a token: never pass it on in the Referer header
  return { title: t("title"), referrer: "no-referrer" };
}

export default async function ConfirmEmailPage({ params }: PageProps<"/[locale]/accounts/confirm/[uid]/[token]">) {
  const { uid, token } = await params;
  return (
    <section className="section">
      <div className="wrap narrow">
        <ConfirmEmail uid={uid} token={token} />
      </div>
    </section>
  );
}
