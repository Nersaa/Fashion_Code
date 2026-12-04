import { useLocale, useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import { money } from "@/lib/format";
import type { Offer } from "@/lib/types";

import { Price } from "./Price";

/** Smart and Premium, then Personal styling next to the one-off services card. */
export function Plans({ offer }: { offer: Offer }) {
  const t = useTranslations("plans");
  const common = useTranslations("common");
  const locale = useLocale();
  const { plans, personal, services, services_from } = offer;

  if (!plans.length && !personal && !services.length) {
    return <p className="empty">{t("empty")}</p>;
  }

  return (
    <div className="plans">
      {plans.map((product) => (
        <article className={`plan${product.is_featured ? " plan--featured" : ""}`} key={product.slug}>
          <header className="plan__head">
            <h3 className="plan__name">{product.name}</h3>
            {product.club_tier === "premium" ? (
              <span className="plan__badge">{t("premiumBadge")}</span>
            ) : product.club_tier === "smart" ? (
              <span className="plan__badge">{t("smartBadge")}</span>
            ) : null}
          </header>
          {product.tagline ? <p className="plan__sub">{product.tagline}</p> : null}
          <ul className="plan__list plan__list--cols">
            {product.features.map((feature) => (
              <li key={feature}>{feature}</li>
            ))}
          </ul>
          <footer className="plan__foot">
            <p className="price">
              <Price product={product} />
            </p>
            <Link className="btn" href={`/billing/checkout/${product.slug}/`}>
              {t("joinPlan", { name: product.name })}
            </Link>
          </footer>
        </article>
      ))}

      {personal || services.length ? (
        <div className="plans__pair">
          {personal ? (
            <article className="plan plan--dark">
              <header className="plan__head">
                <h3 className="plan__name">{personal.name}</h3>
                <span className="plan__badge">{t("personalBadge")}</span>
              </header>
              {personal.tagline ? <p className="plan__sub">{personal.tagline}</p> : null}
              <ul className="plan__list">
                {personal.features.map((feature) => (
                  <li key={feature}>{feature}</li>
                ))}
              </ul>
              <footer className="plan__foot">
                <p className="price">
                  <Price product={personal} />
                </p>
                <Link className="btn btn--sand" href={`/billing/checkout/${personal.slug}/`}>
                  {common("book")}
                </Link>
              </footer>
            </article>
          ) : null}
          {services.length ? (
            <article className="plan">
              <header className="plan__head">
                <h3 className="plan__name">{t("oneOff")}</h3>
                <span className="plan__badge">{t("noSubscription")}</span>
              </header>
              <p className="plan__sub">{t("payOnce")}</p>
              <p className="plan__text">{t("oneOffText")}</p>
              <footer className="plan__foot">
                {services_from ? (
                  <p className="price">{common("from", { price: money(services_from, "EUR", locale) })}</p>
                ) : null}
                <a className="btn btn--line" href="#services">
                  {t("seeServices")}
                </a>
              </footer>
            </article>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
