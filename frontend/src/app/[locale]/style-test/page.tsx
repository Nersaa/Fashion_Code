import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";

import { StyleResult } from "@/components/StyleResult";
import { RestartPreview, StyleTest } from "@/components/StyleTest";
import { Link, redirect } from "@/i18n/navigation";
import { apiGetSignedIn } from "@/lib/api";
import type { StyleTestPage } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("styleTest");
  return { title: t("title"), robots: { index: false } };
}

// The buyer's own test: the questions until it is finished, then the result. ?id=… opens a certain one.
export default async function TestPage({ searchParams }: PageProps<"/[locale]/style-test">) {
  const id = ((await searchParams).id as string | undefined) ?? "";
  const [data, t, locale] = await Promise.all([
    apiGetSignedIn<StyleTestPage>("style-test/", { id }),
    getTranslations("styleTest"),
    getLocale(),
  ]);
  if (!data) {
    const next = `/${locale}/style-test/${id ? `?id=${encodeURIComponent(id)}` : ""}`;
    return redirect({ href: { pathname: "/accounts/login/", query: { next } }, locale });
  }

  if (data.state === "none") {
    return (
      <section className="section">
        <div className="wrap narrow">
          <h1 className="h1">{t("title")}</h1>
          <p className="lead">{t("noneText")}</p>
          <Link className="btn" href={data.product ? `/billing/checkout/${data.product.slug}/` : "/tariffs/"}>
            {t("noneButton")}
          </Link>
        </div>
      </section>
    );
  }

  return (
    <>
      {data.is_preview ? (
        <div className="preview-bar">
          <div className="wrap preview-bar__row">
            <p>{t("preview")}</p>
            {data.state === "done" ? <RestartPreview id={data.id} /> : null}
          </div>
        </div>
      ) : null}
      {data.state === "done" ? (
        <StyleResult result={data.result} />
      ) : (
        <StyleTest key={data.id} id={data.id} questions={data.questions} />
      )}
    </>
  );
}
