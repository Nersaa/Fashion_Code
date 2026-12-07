import "@/styles/main.css";

import type { Metadata } from "next";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Inter, Lora } from "next/font/google";
import { notFound } from "next/navigation";

import { Brand } from "@/components/Brand";
import { Footer } from "@/components/Footer";
import { Header } from "@/components/Header";
import { routing } from "@/i18n/routing";
import { getSite } from "@/lib/api";

// Fonts are served from this site, visitors' browsers never contact Google
const lora = Lora({
  subsets: ["latin", "cyrillic"],
  style: ["normal", "italic"],
  variable: "--font-lora",
  display: "swap",
});
const inter = Inter({ subsets: ["latin", "cyrillic"], variable: "--font-inter", display: "swap" });

export async function generateMetadata({ params }: LayoutProps<"/[locale]">): Promise<Metadata> {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) return {};
  const [site, t] = await Promise.all([getSite(), getTranslations({ locale, namespace: "meta" })]);
  return {
    title: { default: site.name, template: `%s | ${site.name}` },
    description: t("description"),
  };
}

export default async function LocaleLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const [site, t] = await Promise.all([getSite(), getTranslations("nav")]);

  return (
    <html lang={locale} className={`${lora.variable} ${inter.variable}`} suppressHydrationWarning>
      <head>
        {/* Lets the CSS fold the mobile menu only when the script that opens it can run */}
        <script dangerouslySetInnerHTML={{ __html: 'document.documentElement.classList.add("js")' }} />
      </head>
      <body>
        <NextIntlClientProvider>
          <a className="skip" href="#main">
            {t("skip")}
          </a>
          <Header brand={<Brand name={site.name} />} signedIn={Boolean(site.user)} />
          <main id="main">{children}</main>
          <Footer site={site} />
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
