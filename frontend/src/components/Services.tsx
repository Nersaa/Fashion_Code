import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import type { Product } from "@/lib/types";

import { Price } from "./Price";

/** The concept's table: one-off services, then digital products. */
export function Services({ services, digital }: { services: Product[]; digital: Product[] }) {
  const t = useTranslations("services");
  const common = useTranslations("common");
  return (
    <>
      {services.length ? (
        <ul className="offer" aria-label={t("label")}>
          <li className="offer__row offer__row--head" aria-hidden="true">
            <span>{t("service")}</span>
            <span>{t("whatYouGet")}</span>
            <span>{t("price")}</span>
            <span />
          </li>
          {services.map((product) => (
            <li className="offer__row" key={product.slug}>
              <span className="offer__name">{product.name}</span>
              <span className="offer__desc">{product.tagline}</span>
              <span className="offer__price">
                <Price product={product} />
              </span>
              <span className="offer__action">
                {product.coming_soon ? (
                  <span className="tag tag--mute">{t("comingSoon")}</span>
                ) : (
                  <Link className="btn btn--line btn--sm" href={`/billing/checkout/${product.slug}/`}>
                    {common("book")}
                  </Link>
                )}
              </span>
            </li>
          ))}
        </ul>
      ) : null}

      {digital.length ? (
        <div className="offer-group">
          <h3 className="h3">{t("digitalTitle")}</h3>
          <p className="muted">{t("digitalLead")}</p>
          <ul className="offer" aria-label={t("digitalTitle")}>
            <li className="offer__row offer__row--head" aria-hidden="true">
              <span>{t("product")}</span>
              <span>{t("whatsInside")}</span>
              <span>{t("price")}</span>
              <span />
            </li>
            {digital.map((product) => (
              <li className="offer__row" key={product.slug}>
                <span className="offer__name">{product.name}</span>
                <span className="offer__desc">{product.tagline}</span>
                <span className="offer__price">
                  <Price product={product} />
                </span>
                <span className="offer__action">
                  {product.coming_soon ? (
                    <span className="tag tag--mute">{t("comingSoon")}</span>
                  ) : (
                    <Link className="btn btn--line btn--sm" href={`/billing/checkout/${product.slug}/`}>
                      {product.is_free ? t("takeTest") : t("buy")}
                    </Link>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}
