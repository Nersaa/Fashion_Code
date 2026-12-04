import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";

import { LoginForm } from "@/components/AuthForms";
import { Link, redirect } from "@/i18n/navigation";
import { getSite } from "@/lib/api";
import { safeNext } from "@/lib/client";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("signIn") };
}

export default async function LoginPage({ searchParams }: PageProps<"/[locale]/accounts/login">) {
  const next = safeNext((await searchParams).next as string | undefined);
  const [site, t, locale] = await Promise.all([getSite(), getTranslations("auth"), getLocale()]);
  if (site.user) return redirect({ href: "/accounts/", locale });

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
