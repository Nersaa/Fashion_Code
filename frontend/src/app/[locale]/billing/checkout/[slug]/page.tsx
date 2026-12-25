import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";

import { CheckoutForm } from "@/components/BillingForms";
import { EmailNotice } from "@/components/EmailNotice";
import { Price } from "@/components/Price";
import { getPathname, Link } from "@/i18n/navigation";
import { apiGet, getSite } from "@/lib/api";
import { phoneCountries } from "@/lib/phone";
import type { ProductPage } from "@/lib/types";

const getProduct = (slug: string) => apiGet<ProductPage>(`products/${encodeURIComponent(slug)}/`);

export async function generateMetadata({ params }: PageProps<"/[locale]/billing/checkout/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  const { product } = await getProduct(slug);
  return { title: product.name };
}

export default async function CheckoutPage({ params }: PageProps<"/[locale]/billing/checkout/[slug]">) {
  const { slug } = await params;
  const [{ product, consent_label, payments_enabled, needs_contact, contact }, site, t, auth, locale] = await Promise.all([
    getProduct(slug),
    getSite(),
    getTranslations("checkout"),
    getTranslations("auth"),
    getLocale(),
  ]);
  // After signing in or up the buyer comes back to this page
  const here = getPathname({ href: `/billing/checkout/${product.slug}/`, locale });
  const withNext = (pathname: string) => ({ pathname, query: { next: here } });

  return (
    <section className="section">
      <div className="wrap narrow">
        <Link className="back" href="/tariffs/">
          ← {t("allPlans")}
        </Link>
        <h1 className="h1">{product.name}</h1>
        <p className="price checkout__price">
          <Price product={product} />
        </p>
        {product.tagline ? <p>{product.tagline}</p> : null}
        <ul className="ticks">
          {product.features.map((feature) => (
            <li key={feature}>{feature}</li>
          ))}
        </ul>

        {!product.is_purchasable || !payments_enabled ? (
          <div className="patch">
            <p className="patch__title">{t("soonTitle")}</p>
            <p>{t("soonText")}</p>
          </div>
        ) : site.user ? (
          <>
            {site.user.email_confirmed ? null : <EmailNotice email={site.user.email} />}
            <CheckoutForm
              slug={product.slug}
              consentLabel={consent_label}
              countries={needs_contact ? phoneCountries(locale) : undefined}
              contact={contact}
              loginUrl={getPathname({ href: withNext("/accounts/login/"), locale })}
            />
          </>
        ) : (
          <div className="patch">
            <p>{t("signInFirst")}</p>
            <div className="actions">
              <Link className="btn" href={withNext("/accounts/signup/")}>
                {auth("createAccount")}
              </Link>
              <Link className="btn btn--line" href={withNext("/accounts/login/")}>
                {auth("signIn")}
              </Link>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
