import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import Image from "next/image";

import { IconLock } from "@/components/IconLock";
import { LookGrid } from "@/components/LookCard";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { apiGet, getSite } from "@/lib/api";
import { money } from "@/lib/format";
import { sharePreview } from "@/lib/share";
import type { LookPage } from "@/lib/types";

const getLook = (slug: string) => apiGet<LookPage>(`looks/${encodeURIComponent(slug)}/`);

export async function generateMetadata({ params }: PageProps<"/[locale]/looks/[slug]">): Promise<Metadata> {
  const { slug, locale } = await params;
  const [{ look }, site] = await Promise.all([getLook(slug), getSite()]);
  const text = look.description || look.title;
  return {
    title: look.title,
    description: text.length > 160 ? `${text.slice(0, 159)}…` : text,
    // A shared open look shows its photo; the cover of a locked one stays blurred on the site
    ...(look.cover && !look.is_locked ? { openGraph: sharePreview(site, locale as Locale, look.cover) } : {}),
  };
}

export default async function LookDetailPage({ params }: PageProps<"/[locale]/looks/[slug]">) {
  const { slug } = await params;
  const [{ look, can_see, items, more }, t, common, locale] = await Promise.all([
    getLook(slug),
    getTranslations("look"),
    getTranslations("common"),
    getLocale(),
  ]);

  return (
    <>
      <section className="section">
        <div className="wrap">
          <Link className="back" href="/looks/">
            ← {common("allLooks")}
          </Link>

          {!look.is_published ? (
            <div className="patch">
              <p>{t("status", { status: look.status_label })}</p>
            </div>
          ) : null}

          <div className={`look-head${can_see ? "" : " is-locked"}`}>
            <div className="look-head__media">
              {look.cover ? (
                <Image src={look.cover} alt={can_see ? look.title : ""} fill sizes="(min-width: 900px) 520px, 100vw" preload />
              ) : null}
            </div>
            <div>
              <div className="tags">
                <span className="tag">{look.is_locked ? look.tier_label : common("free")}</span>
                <span className="tag tag--mute">{look.season_label}</span>
              </div>
              <h1 className="h1">{look.title}</h1>
              {look.description ? (
                <p className="lead">
                  {look.description.split("\n").map((line, index) => (
                    <span key={index}>
                      {index > 0 ? <br /> : null}
                      {line}
                    </span>
                  ))}
                </p>
              ) : null}

              {can_see ? (
                items.length ? (
                  <>
                    <p className="muted">{t("piecesWithLinks", { count: items.length })}</p>
                    <a className="btn btn--line" href="#pieces">
                      {t("seePieces")}
                    </a>
                  </>
                ) : (
                  <p className="muted">{t("piecesComing")}</p>
                )
              ) : (
                <div className="patch" id="join">
                  <p className="patch__title">
                    <IconLock />
                    {t("lockedTitle", { tier: look.tier_label })}
                  </p>
                  <p>
                    {t("lockedInside", { count: look.items_count })} {t("weekly")}
                  </p>
                  <div className="actions">
                    <Link className="btn" href="/#tariffs">
                      {common("join")}
                    </Link>
                    <Link className="link" href={{ pathname: "/looks/", query: { access: "free" } }}>
                      {common("seeFreeLooks")}
                    </Link>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {can_see && items.length ? (
        <section className="section section--tint" id="pieces">
          <div className="wrap">
            <h2 className="h2">{t("piecesTitle")}</h2>
            <div className="items">
              {items.map((item) => (
                <article className="item" key={item.id}>
                  <div className="item__media">
                    {item.image ? (
                      // Served by Django only to members, so not passed through the image optimizer
                      <Image src={item.image} alt={item.title} fill sizes="(min-width: 900px) 260px, 50vw" unoptimized />
                    ) : null}
                  </div>
                  <p className="item__shop">{item.shop}</p>
                  <h3 className="item__title">{item.title}</h3>
                  {item.price ? <p className="item__price">{money(item.price, item.currency, locale)}</p> : null}
                  <a className="btn btn--line btn--sm" href={item.go_url} target="_blank" rel="noopener nofollow">
                    {t("openInShop")}
                  </a>
                </article>
              ))}
            </div>
          </div>
        </section>
      ) : null}

      {more.length ? (
        <section className="section">
          <div className="wrap">
            <h2 className="h2">{t("more")}</h2>
            <LookGrid looks={more} />
          </div>
        </section>
      ) : null}
    </>
  );
}
