import { useLocale, useTranslations } from "next-intl";

import { money } from "@/lib/format";
import type { Product } from "@/lib/types";

/** "Free", "from 250 €" or "29 €", with the small note ("/ month") after it. */
export function Price({ product }: { product: Product }) {
  const t = useTranslations("common");
  const locale = useLocale();
  const amount = money(product.price, product.currency, locale);
  return (
    <>
      {product.is_free ? t("free") : product.price_from ? t("from", { price: amount }) : amount}
      {product.price_note ? (
        <>
          {" "}
          <small>{product.price_note}</small>
        </>
      ) : null}
    </>
  );
}
