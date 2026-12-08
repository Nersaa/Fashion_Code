import type { Metadata } from "next";
import { redirect as goTo } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { LoginForm } from "@/components/AuthForms";
import { SignedInNotice } from "@/components/SignedInNotice";
import { Link } from "@/i18n/navigation";
import { getSite } from "@/lib/api";
import { safeNext } from "@/lib/client";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("signIn") };
}

export default async function LoginPage({ searchParams }: PageProps<"/[locale]/accounts/login">) {
  const next = safeNext((await searchParams).next as string | undefined);
  const [site, t] = await Promise.all([getSite(), getTranslations("auth")]);
  if (site.user) {
    // Came here on the way somewhere (e.g. to pay): carry on there
    if (next) return goTo(next);
    return <SignedInNotice title={t("signIn")} email={site.user.email} />;
  }

  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("signIn")}</h1>
        <LoginForm next={next} />
        <p className="small">
          <Link className="link" href="/accounts/password-reset/">
            {t("forgot")}
          </Link>
        </p>
        <p className="small">
          {t("noAccount")}{" "}
          <Link className="link" href={{ pathname: "/accounts/signup/", query: next ? { next } : {} }}>
            {t("createOne")}
          </Link>
        </p>
      </div>
    </section>
  );
}
