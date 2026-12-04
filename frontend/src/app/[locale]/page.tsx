import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import Image from "next/image";

import { LookGrid } from "@/components/LookCard";
import { Plans } from "@/components/Plans";
import { Services } from "@/components/Services";
import { Shots } from "@/components/Shots";
import { Link } from "@/i18n/navigation";
import { apiGet, getSite } from "@/lib/api";
import { brandLines, monogram } from "@/lib/format";
import type { Home } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const site = await getSite();
  return { title: { absolute: `${site.name}: ${site.slogan}` } };
}

const FAQ = ["join", "tiers", "renew", "pay", "cancel", "install", "langs"] as const;

export default async function HomePage() {
  const [site, home, t] = await Promise.all([getSite(), apiGet<Home>("home/"), getTranslations("home")]);
  const common = await getTranslations("common");
  const { profile } = site;
  const aboutPhoto = profile.about_photo || profile.photo;
  const looks = [...home.open_looks, ...home.locked_looks];
  const { services, digital } = home.offer;

  return (
    <>
      <section className="hero">
        <div className="wrap hero__grid">
          <div>
            <h1 className="display">
              {brandLines(site.name).map((line, index) => (
                <span key={line}>
                  {index > 0 ? <br /> : null}
                  {line}
                </span>
              ))}
            </h1>
            <p className="slogan">{site.slogan}</p>
            <p className="hero__intro">
              {t("tagline")} {t("intro")}
            </p>
            <div className="actions">
              <a className="btn btn--sand" href="#tariffs">
                {common("join")}
              </a>
              <a className="link link--light" href="#looks">
                {common("seeFreeLooks")}
              </a>
            </div>
            <div className="hero__rule" aria-hidden="true" />
            {profile.name || profile.instagram_url ? (
              <p className="hero__face">
                {profile.name ? t("stylist", { name: profile.name }) : null}{" "}
                {profile.instagram_url ? (
                  <a href={profile.instagram_url} target="_blank" rel="noopener">
                    {profile.instagram_handle}
                  </a>
                ) : null}
              </p>
            ) : null}
          </div>
          <figure className={`portrait${profile.photo ? "" : " portrait--empty"}`}>
            {profile.photo ? (
              <Image src={profile.photo} alt={profile.name} fill sizes="(min-width: 900px) 440px, 90vw" preload />
            ) : (
              <span className="monogram" aria-hidden="true">
                {monogram(site.name)}
              </span>
            )}
          </figure>
        </div>
      </section>

      <section className="section" id="about">
        <div className="wrap about">
          <figure className={`about__photo${aboutPhoto ? "" : " about__photo--empty"}`}>
            {aboutPhoto ? (
              <Image src={aboutPhoto} alt={profile.name} fill sizes="(min-width: 900px) 480px, 100vw" />
            ) : (
              <span className="monogram" aria-hidden="true">
                {monogram(site.name)}
              </span>
            )}
          </figure>
          <div className="about__text">
            <p className="eyebrow">{t("aboutEyebrow")}</p>
            <h2 className="h2">{profile.name ? t("aboutHi", { name: profile.name }) : t("aboutFallback")}</h2>
            {profile.about_paragraphs.map((paragraph, index) => (
              <p key={index} className={index === 0 ? "quote" : undefined}>
                {paragraph}
              </p>
            ))}
            {profile.points.length ? (
              <ul className="points">
                {profile.points.map((point) => (
                  <li key={point}>{point}</li>
                ))}
              </ul>
            ) : null}
          </div>
        </div>
      </section>

      <section className="section section--tint" id="looks">
        <div className="wrap">
          <div className="section__head">
            <p className="eyebrow">{t("looksEyebrow")}</p>
            <h2 className="h2">{t("looksTitle")}</h2>
            <p className="lead">{t("looksLead")}</p>
          </div>
          {looks.length ? (
            <>
              <LookGrid looks={looks} />
              <p className="section__more">
                <Link className="link" href="/looks/">
                  {common("allLooks")}
                </Link>
              </p>
            </>
          ) : (
            <p className="empty">{t("looksEmpty")}</p>
          )}
        </div>
      </section>

      <section className="section" id="club">
        <div className="wrap">
          <div className="section__head">
            <p className="eyebrow">{t("clubEyebrow")}</p>
            <h2 className="h2">{t("clubTitle")}</h2>
            <p className="lead">{t("clubLead")}</p>
          </div>
          <div className="rubrics">
            <article className="rubric">
              <h3>{t("rubrics.weekTitle")}</h3>
              <p>{t("rubrics.weekText")}</p>
            </article>
            <article className="rubric">
              <h3>{t("rubrics.occasionTitle")}</h3>
              <p>{t("rubrics.occasionText")}</p>
            </article>
            <article className="rubric">
              <h3>{t("rubrics.salesTitle")}</h3>
              <p>{t("rubrics.salesText")}</p>
            </article>
            <article className="rubric">
              <h3>{t("rubrics.brandsTitle")}</h3>
              <p>{t("rubrics.brandsText")}</p>
            </article>
            <article className="rubric rubric--premium">
              <h3>
                Luxury edit <span className="tag">Premium</span>
              </h3>
              <p>{t("rubrics.luxuryText")}</p>
            </article>
            <article className="rubric rubric--premium">
              <h3>
                {t("rubrics.askTitle")} <span className="tag">Premium</span>
              </h3>
              <p>{t("rubrics.askText")}</p>
            </article>
          </div>

          {home.posts.length ? <Shots shots={home.posts} alt={t("postAlt")} /> : null}

          <div className="journey">
            <div>
              <h3 className="h3">{t("howTitle")}</h3>
              <p className="journey__why">{t("howWhy")}</p>
            </div>
            <ol className="steps">
              <li>
                <span>{t("steps.see")}</span>
              </li>
              <li>
                <span>{t("steps.browse")}</span>
              </li>
              <li>
                <span>{t("steps.pay")}</span>
              </li>
              <li className="is-key">
                <span>
                  <strong>{t("steps.link")}</strong> {t("steps.linkNote")}
                </span>
              </li>
              <li>
                <span>{t("steps.inside")}</span>
              </li>
            </ol>
          </div>
        </div>
      </section>

      <section className="section section--tint" id="tariffs">
        <div className="wrap">
          <div className="section__head">
            <p className="eyebrow">{t("plansEyebrow")}</p>
            <h2 className="h2">{t("plansTitle")}</h2>
            <p className="lead">{t("plansLead")}</p>
          </div>
          <Plans offer={home.offer} />
        </div>
      </section>

      {services.length || digital.length ? (
        <section className="section" id="services">
          <div className="wrap">
            <div className="section__head">
              <p className="eyebrow">{t("servicesEyebrow")}</p>
              <h2 className="h2">{t("servicesTitle")}</h2>
              <p className="lead">{t("servicesLead")}</p>
            </div>
            <Services services={services} digital={digital} />
          </div>
        </section>
      ) : null}

      {home.reviews.length ? (
        <section className="section section--tint" id="reviews">
          <div className="wrap">
            <div className="section__head">
              <p className="eyebrow">{t("reviewsEyebrow")}</p>
              <h2 className="h2">{t("reviewsTitle")}</h2>
            </div>
            <Shots shots={home.reviews} alt={t("reviewAlt")} />
          </div>
        </section>
      ) : null}

      <section className="section" id="faq">
        <div className="wrap">
          <div className="section__head">
            <p className="eyebrow">{t("faqEyebrow")}</p>
            <h2 className="h2">{t("faqTitle")}</h2>
          </div>
          <div className="faq">
            {FAQ.map((key) => (
              <details key={key}>
                <summary>{t(`faq.${key}Q`)}</summary>
                <p>{t(`faq.${key}A`)}</p>
              </details>
            ))}
            <details>
              <summary>{t("faq.refundQ")}</summary>
              <p>
                {t.rich("faq.refundA", {
                  link: (chunks) => (
                    <Link className="link" href="/refunds/">
                      {chunks}
                    </Link>
                  ),
                })}
              </p>
            </details>
          </div>
        </div>
      </section>
    </>
  );
}
