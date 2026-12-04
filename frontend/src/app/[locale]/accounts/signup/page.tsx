import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";

import { SignupForm } from "@/components/AuthForms";
import { Link, redirect } from "@/i18n/navigation";
import { getSite } from "@/lib/api";
import { safeNext } from "@/lib/client";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("createAccount") };
}

export default async function SignupPage({ searchParams }: PageProps<"/[locale]/accounts/signup">) {
  const next = safeNext((await searchParams).next as string | undefined);
  const [site, t, locale] = await Promise.all([getSite(), getTranslations("auth"), getLocale()]);
  if (site.user) return redirect({ href: "/accounts/", locale });

  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("createAccount")}</h1>
        <p className="muted">{t("signupLead")}</p>
        <SignupForm next={next} />
        <p className="small">
          {t("haveAccount")}{" "}
          <Link className="link" href={{ pathname: "/accounts/login/", query: next ? { next } : {} }}>
            {t("signIn")}
          </Link>
        </p>
      </div>
    </section>
  );
}
