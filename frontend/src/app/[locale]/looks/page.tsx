import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { LookGrid } from "@/components/LookCard";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api";
import type { LooksPage } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("looks");
  return { title: t("title") };
}

type Search = { season?: string; access?: string; page?: string };

export default async function LooksListPage({ searchParams }: PageProps<"/[locale]/looks">) {
  const { season, access, page } = (await searchParams) as Search;
  const [data, t] = await Promise.all([
    apiGet<LooksPage>("looks/", { season, access, page }),
    getTranslations("looks"),
  ]);
  const common = await getTranslations("common");
  const pageHref = (number: number) => ({
    pathname: "/looks/",
    query: { ...(data.season && { season: data.season }), ...(data.access && { access: data.access }), page: number },
  });

  return (
    <section className="section">
      <div className="wrap">
        <div className="section__head">
          <h1 className="h1">{t("title")}</h1>
          <p className="lead">{t("lead")}</p>
        </div>
        <nav className="chips" aria-label={t("filter")}>
          <Link className={`chip${!data.season && !data.access ? " is-active" : ""}`} href="/looks/">
            {t("all")}
          </Link>
          <Link
            className={`chip${data.access === "free" ? " is-active" : ""}`}
            href={{ pathname: "/looks/", query: { access: "free" } }}
          >
            {common("free")}
          </Link>
          {data.seasons.map(({ value, label }) => (
            <Link
              key={value}
              className={`chip${data.season === value ? " is-active" : ""}`}
              href={{ pathname: "/looks/", query: { season: value } }}
            >
              {label}
            </Link>
          ))}
        </nav>

        {data.results.length ? (
          <>
            <LookGrid looks={data.results} />
            {data.num_pages > 1 ? (
              <nav className="pager" aria-label={t("pages")}>
                {data.page > 1 ? (
                  <Link className="btn btn--line btn--sm" href={pageHref(data.page - 1)}>
                    {t("previous")}
                  </Link>
                ) : null}
                <span className="muted">{t("pageOf", { number: data.page, total: data.num_pages })}</span>
                {data.page < data.num_pages ? (
                  <Link className="btn btn--line btn--sm" href={pageHref(data.page + 1)}>
                    {t("next")}
                  </Link>
                ) : null}
              </nav>
            ) : null}
          </>
        ) : (
          <div className="empty">
            <p>{t("empty")}</p>
            <Link className="btn btn--line" href="/looks/">
              {t("showAll")}
            </Link>
          </div>
        )}
      </div>
    </section>
  );
}
