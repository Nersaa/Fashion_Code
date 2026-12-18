import type { ReactNode } from "react";
import { getLocale, getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import { legalTexts, type LegalKind } from "@/legal";
import type { Block } from "@/legal/types";
import { getSite } from "@/lib/api";
import { longDate } from "@/lib/format";

type Value = { text: string; pending: boolean; href?: string };

const DOCUMENTS = [
  { key: "terms", href: "/terms/" },
  { key: "refunds", href: "/refunds/" },
  { key: "privacy", href: "/privacy/" },
  { key: "cookies", href: "/cookies/" },
] as const;

/** Puts the seller's details into "{seller}"-style places; ones not filled in yet are highlighted. */
function fill(text: string, values: Record<string, Value>): ReactNode[] {
  return text.split(/(\{\w+\})/).map((part, i) => {
    const value = /^\{\w+\}$/.test(part) ? values[part.slice(1, -1)] : undefined;
    if (!value) return part;
    if (value.pending) {
      return (
        <mark key={i} className="legal__pending">
          {value.text}
        </mark>
      );
    }
    return value.href ? (
      <a key={i} className="link" href={value.href}>
        {value.text}
      </a>
    ) : (
      <span key={i}>{value.text}</span>
    );
  });
}

/** The public offer, the privacy policy and the refund rules share one layout: the date, a short
 * summary in plain words, contents, then the sections (numbered clauses for the offer). */
export async function LegalDocument({ kind }: { kind: LegalKind }) {
  const [locale, site, footer] = await Promise.all([getLocale(), getSite(), getTranslations("footer")]);
  const { ui, ...docs } = legalTexts(locale);
  const doc = docs[kind];
  const profile = site.profile;
  const values: Record<string, Value> = {
    brand: { text: site.name, pending: false },
    seller: { text: profile.seller_name || ui.pending.seller, pending: !profile.seller_name },
    taxId: { text: profile.seller_tax_id || ui.pending.taxId, pending: !profile.seller_tax_id },
    address: { text: profile.seller_address || ui.pending.address, pending: !profile.seller_address },
    email: profile.email
      ? { text: profile.email, pending: false, href: `mailto:${profile.email}` }
      : { text: ui.pending.email, pending: true },
  };
  const sellerPending = !profile.seller_name || !profile.seller_tax_id || !profile.seller_address;
  const paragraph = (block: string, key: string, number?: string) =>
    number ? (
      <p key={key} className="legal__clause">
        <span className="legal__num">{number}</span>
        <span>{fill(block, values)}</span>
      </p>
    ) : (
      <p key={key}>{fill(block, values)}</p>
    );
  const basis = (laws: string[] | undefined, indent: boolean) =>
    laws?.length ? (
      <p className={indent ? "legal__basis legal__basis--indent" : "legal__basis"}>
        <span className="legal__basis-label">{ui.basis}:</span> {laws.join("; ")}
      </p>
    ) : null;
  const list = (items: string[], key: string) => (
    <ul key={key} className={doc.numbered ? "legal__list legal__list--indent" : "legal__list"}>
      {items.map((item, i) => (
        <li key={i}>{fill(item, values)}</li>
      ))}
    </ul>
  );

  return (
    <section className="section">
      <article className="wrap narrow legal">
        <header className="legal__head">
          <h1 className="h1">{doc.title}</h1>
          <p className="lead">{fill(doc.lead, values)}</p>
          <p className="legal__updated">{ui.updated.replace("{date}", longDate(doc.updated, locale))}</p>
        </header>

        <aside className="patch legal__summary">
          <h2 className="patch__title">{ui.summary}</h2>
          <ul className="legal__list">
            {doc.summary.map((point, i) => (
              <li key={i}>{fill(point, values)}</li>
            ))}
          </ul>
        </aside>

        {sellerPending ? <p className="legal__notice">{ui.pendingNotice}</p> : null}

        {doc.intro.map((text, i) => paragraph(text, `intro-${i}`))}
        {basis(doc.basis, false)}

        <nav className="legal__toc" aria-label={ui.contents}>
          <h2 className="legal__toc-title">{ui.contents}</h2>
          <ol>
            {doc.sections.map((section) => (
              <li key={section.id}>
                <a href={`#${section.id}`}>{section.title}</a>
              </li>
            ))}
          </ol>
        </nav>

        {doc.sections.map((section, s) => {
          let clause = 0;
          return (
            <section key={section.id} id={section.id} className="legal__section">
              <h2 className="h3">
                {doc.numbered ? <span className="legal__num">{s + 1}.</span> : null}
                {section.title}
              </h2>
              {section.body.map((block: Block, b) =>
                typeof block === "string"
                  ? paragraph(block, `${section.id}-${b}`, doc.numbered ? `${s + 1}.${++clause}` : undefined)
                  : list(block, `${section.id}-${b}`),
              )}
              {basis(section.basis, Boolean(doc.numbered))}
            </section>
          );
        })}

        <footer className="legal__related">
          <h2 className="legal__toc-title">{ui.related}</h2>
          <ul>
            {DOCUMENTS.filter((item) => item.key !== kind).map((item) => (
              <li key={item.key}>
                <Link className="link" href={item.href}>
                  {footer(item.key)}
                </Link>
              </li>
            ))}
          </ul>
        </footer>
      </article>
    </section>
  );
}
