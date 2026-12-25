import type { Metadata } from "next";

import type { Locale } from "@/i18n/routing";

import type { Site } from "./types";

const OG_LOCALES: Record<Locale, string> = { en: "en_US", ru: "ru_RU", uk: "uk_UA" };

/** How a link to the site looks in Telegram, Instagram and so on. The title and description come
 * from the page itself; without `photo` the picture is app/[locale]/opengraph-image.png.
 * `photo` is a path under /media/: it goes through the image optimizer, messengers skip heavy files. */
export function sharePreview(site: Site, locale: Locale, photo?: string): Metadata["openGraph"] {
  return {
    type: "website",
    siteName: site.name,
    locale: OG_LOCALES[locale],
    ...(photo ? { images: [`/_next/image/?url=${encodeURIComponent(photo)}&w=1200&q=75`] } : {}),
  };
}
