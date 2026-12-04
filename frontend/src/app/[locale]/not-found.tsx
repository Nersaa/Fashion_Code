import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

export default function NotFound() {
  const t = useTranslations();
  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("errors.notFoundTitle")}</h1>
        <p>{t("errors.notFoundText")}</p>
        <Link className="btn" href="/">
          {t("common.backHome")}
        </Link>
      </div>
    </section>
  );
}
