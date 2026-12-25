import type { MetadataRoute } from "next";

import { routing } from "@/i18n/routing";
import { apiGet, getSite } from "@/lib/api";
import type { LooksPage } from "@/lib/types";

const PAGES = ["", "looks/", "tariffs/", "terms/", "refunds/", "privacy/", "cookies/"];

async function lookPages(): Promise<string[]> {
  const slugs: string[] = [];
  for (let page = 1, last = 1; page <= last; page += 1) {
    const answer = await apiGet<LooksPage>("looks/", { page });
    last = answer.num_pages;
    slugs.push(...answer.results.map((look) => `looks/${look.slug}/`));
  }
  return slugs;
}

/** Every public page in every language, each pointing at its translations. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [site, looks] = await Promise.all([getSite(), lookPages()]);
  const address = (locale: string, page: string) => `${site.url}/${locale}/${page}`;
  return [...PAGES, ...looks].flatMap((page) => {
    const languages = Object.fromEntries(routing.locales.map((locale) => [locale, address(locale, page)]));
    return routing.locales.map((locale) => ({ url: address(locale, page), alternates: { languages } }));
  });
}
