import { useTranslations } from "next-intl";
import Image from "next/image";

import { Link } from "@/i18n/navigation";
import type { LookCard as Look } from "@/lib/types";

import { IconLock } from "./IconLock";

export function LookCard({ look }: { look: Look }) {
  const t = useTranslations("lookCard");
  return (
    <Link className={`look${look.is_locked ? " look--locked" : ""}`} href={`/looks/${look.slug}/`}>
      <div className="look__media">
        {look.cover ? <Image src={look.cover} alt="" fill sizes="(min-width: 900px) 380px, 50vw" /> : null}
        {look.is_locked ? (
          <div className="look__lock">
            <IconLock />
            <strong>{t("locked")}</strong>
            <span className="tag">{look.tier_label}</span>
          </div>
        ) : null}
      </div>
      <h3 className="look__title">{look.title}</h3>
      <p className="look__meta">
        {look.season_label}, {t("pieces", { count: look.items_count })}
      </p>
    </Link>
  );
}

export function LookGrid({ looks }: { looks: Look[] }) {
  return (
    <div className="looks">
      {looks.map((look) => (
        <LookCard key={look.slug} look={look} />
      ))}
    </div>
  );
}
