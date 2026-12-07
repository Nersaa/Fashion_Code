"use client";

import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Link, usePathname } from "@/i18n/navigation";
import { LOCALE_LABELS, routing } from "@/i18n/routing";

export function Header({ brand, signedIn }: { brand: React.ReactNode; signedIn: boolean }) {
  const t = useTranslations("nav");
  const locale = useLocale();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [open, setOpen] = useState(false);
  const query = Object.fromEntries(searchParams.entries());

  return (
    <header className="topbar">
      <div className="wrap topbar__row">
        {brand}

        <nav
          id="site-nav"
          className={`nav${open ? " is-open" : ""}`}
          aria-label={t("mainMenu")}
          // Links to sections of the same page close the menu
          onClick={(event) => {
            if ((event.target as HTMLElement).closest("a")) setOpen(false);
          }}
        >
          <Link href="/#about">{t("about")}</Link>
          <Link href="/looks/">{t("looks")}</Link>
          <Link href="/#club">{t("club")}</Link>
          <Link href="/#tariffs">{t("plans")}</Link>
          <Link href="/#services">{t("services")}</Link>
          <Link href="/#faq">{t("questions")}</Link>
          {signedIn ? (
            <Link href="/accounts/">{t("account")}</Link>
          ) : (
            <Link href="/accounts/login/">{t("signIn")}</Link>
          )}
          <Link className="btn btn--sand btn--sm" href="/#tariffs">
            {t("join")}
          </Link>
        </nav>

        <nav className="langs" aria-label={t("language")}>
          {routing.locales.map((code) => (
            <Link
              key={code}
              href={{ pathname, query }}
              locale={code}
              lang={code}
              title={LOCALE_LABELS[code].name}
              aria-current={code === locale ? "true" : undefined}
            >
              {LOCALE_LABELS[code].label}
            </Link>
          ))}
        </nav>

        <button
          className="menu-toggle"
          type="button"
          aria-expanded={open}
          aria-controls="site-nav"
          onClick={() => setOpen(!open)}
        >
          {open ? t("close") : t("menu")}
        </button>
      </div>
    </header>
  );
}
