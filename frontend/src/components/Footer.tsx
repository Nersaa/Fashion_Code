import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { Site } from "@/lib/types";

import { Brand } from "./Brand";
import { SignOutButton } from "./SignOutButton";

export async function Footer({ site }: { site: Site }) {
  const t = await getTranslations("footer");
  const nav = await getTranslations("nav");
  const { profile, user } = site;
  const hasContacts = profile.instagram_url || profile.tiktok_url || profile.telegram_url || profile.email;

  return (
    <footer className="footer">
      <div className="wrap footer__grid">
        <div>
          <Brand name={site.name} />
          <p className="footer__slogan">{site.slogan}</p>
        </div>
        <nav aria-labelledby="footer-sections">
          <h2 id="footer-sections">{t("sections")}</h2>
          <Link href="/#about">{nav("about")}</Link>
          <Link href="/looks/">{nav("looks")}</Link>
          <Link href="/#club">{nav("club")}</Link>
          <Link href="/#tariffs">{nav("plans")}</Link>
          <Link href="/#services">{nav("services")}</Link>
          <Link href="/#faq">{nav("questions")}</Link>
        </nav>
        {hasContacts ? (
          <nav aria-labelledby="footer-follow">
            <h2 id="footer-follow">{t("contacts")}</h2>
            {profile.instagram_url ? (
              <a href={profile.instagram_url} rel="noopener" target="_blank">
                Instagram
              </a>
            ) : null}
            {profile.tiktok_url ? (
              <a href={profile.tiktok_url} rel="noopener" target="_blank">
                TikTok
              </a>
            ) : null}
            {profile.telegram_url ? (
              <a href={profile.telegram_url} rel="noopener" target="_blank">
                Telegram
              </a>
            ) : null}
            {profile.email ? <a href={`mailto:${profile.email}`}>{profile.email}</a> : null}
          </nav>
        ) : null}
        <nav aria-labelledby="footer-docs">
          <h2 id="footer-docs">{t("documents")}</h2>
          <Link href="/privacy/">{t("privacy")}</Link>
          <Link href="/terms/">{t("terms")}</Link>
          <Link href="/refunds/">{t("refunds")}</Link>
          <Link href="/cookies/">{t("cookies")}</Link>
        </nav>
      </div>
      <div className="wrap footer__base">
        <span>
          © {new Date().getFullYear()} {site.name}
        </span>
        <span>
          {user ? (
            <>
              {user.is_staff ? (
                <>
                  {/* The admin is a Django page, not part of this app */}
                  {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
                  <a href="/admin/">{t("admin")}</a>&emsp;
                </>
              ) : null}
              <Link href="/accounts/">{t("account")}</Link>&emsp;
              <SignOutButton label={t("signOut")} />
            </>
          ) : (
            <Link href="/accounts/login/">{t("signIn")}</Link>
          )}
        </span>
      </div>
    </footer>
  );
}
