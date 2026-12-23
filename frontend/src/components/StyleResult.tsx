import { useLocale, useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import { money } from "@/lib/format";
import type { StyleTestResult, TypeText } from "@/lib/types";

import { LookGrid } from "./LookCard";
import { TelegramAccess } from "./TelegramAccess";

/** The finished test: the type, how the answers split, what to wear, then the closed channel. */
export function StyleResult({ result }: { result: StyleTestResult }) {
  const t = useTranslations("styleTest");
  const { channel, looks, parts, scores, total } = result;
  const most = Math.max(...scores.map((score) => score.count), 1);

  return (
    <>
      <section className="verdict">
        <div className="wrap verdict__grid">
          <div>
            <p className="verdict__label">{t("yourType")}</p>
            <h1 className="verdict__name">{result.name}</h1>
            {result.motto ? <p className="slogan">{result.motto}</p> : null}
            <p className="verdict__text">{result.description}</p>
          </div>
          <div>
            <h2 className="verdict__label" id="scores-title">
              {t("scoresTitle", { total })}
            </h2>
            <ul className="scores" aria-labelledby="scores-title">
              {scores.map((score) => (
                <li key={score.name} className={score.is_close ? "is-close" : undefined}>
                  <span>{score.name}</span>
                  <span className="scores__count">{score.count}</span>
                  <span className="scores__bar" aria-hidden="true">
                    <span style={{ width: `${(score.count / most) * 100}%` }} />
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="wrap">
          <Wear text={result} />
          {parts.map((part) => (
            <article className="type-part" key={part.key}>
              <h2 className="h2">{part.name}</h2>
              {part.motto ? <p className="type-part__motto">{part.motto}</p> : null}
              <p className="lead">{part.description}</p>
              <Wear text={part} />
            </article>
          ))}
          <p className="muted small verdict__note">{t("note")}</p>
        </div>
      </section>

      <section className="section section--tint">
        <div className="wrap">
          {looks.length ? (
            <>
              <div className="section__head">
                <h2 className="h2">{t("looksTitle")}</h2>
                <p className="lead">
                  {t("looksLead")} {looks.some((look) => look.is_locked) ? t("looksLocked") : null}
                </p>
              </div>
              <LookGrid looks={looks} />
            </>
          ) : null}
          <ChannelOffer channel={channel} />
        </div>
      </section>
    </>
  );
}

/** "Your visual code" and "Try this". The outfit reads as a formula: jacket + trousers + jewellery. */
function Wear({ text }: { text: TypeText }) {
  const t = useTranslations("styleTest");
  const [first, ...rest] = text.advice.includes(" + ") ? text.advice.split(/(?<=\.)\s+/) : ["", text.advice];
  if (!text.code && !text.advice) return null;
  return (
    <div className={`wear${text.code ? "" : " wear--single"}`}>
      {text.code ? (
        <div>
          <h3 className="wear__title">{t("code")}</h3>
          <p>{text.code}</p>
        </div>
      ) : null}
      {text.advice ? (
        <div>
          <h3 className="wear__title">{t("advice")}</h3>
          {first ? <p className="wear__formula">{first.replace(/\.$/, "")}</p> : null}
          {rest
            .join(" ")
            .split("\n\n")
            .filter(Boolean)
            .map((paragraph) => (
              <p key={paragraph}>{paragraph}</p>
            ))}
        </div>
      ) : null}
    </div>
  );
}

/** Subscribers get the way into the channel, everyone else the subscription. */
function ChannelOffer({ channel }: { channel: StyleTestResult["channel"] }) {
  const t = useTranslations("styleTest");
  const locale = useLocale();
  const { has_access, plan, telegram } = channel;

  if (has_access) {
    return (
      <div className="patch channel-offer">
        <h2 className="patch__title">{t("channelTitle")}</h2>
        <p>{t("channelMember")}</p>
        <TelegramAccess status={telegram} />
      </div>
    );
  }
  if (!plan?.is_purchasable) return null;
  const price = `${money(plan.price, plan.currency, locale)} ${plan.price_note}`.trim();
  return (
    <div className="plan plan--dark channel-offer">
      <h2 className="plan__name">{t("channelTitle")}</h2>
      <p className="channel-offer__text">{t("channelText")}</p>
      <div className="actions">
        <Link className="btn btn--sand" href={`/billing/checkout/${plan.slug}/`}>
          {t("channelButton", { price })}
        </Link>
        <span className="channel-offer__note">{t("channelNote")}</span>
      </div>
    </div>
  );
}
