"use client";

import { useTranslations } from "next-intl";

export default function PageError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useTranslations("errors");
  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{t("failedTitle")}</h1>
        <p>{t("failedText")}</p>
        <button type="button" className="btn" onClick={() => reset()}>
          {t("retry")}
        </button>
      </div>
    </section>
  );
}
