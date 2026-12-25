import type { MetadataRoute } from "next";

import { getSite } from "@/lib/api";

// Search engines read the public pages; accounts, payments and Django's own addresses aren't for them.
// The admin's address is deliberately not listed: this file is public.
export default async function robots(): Promise<MetadataRoute.Robots> {
  const site = await getSite();
  return {
    rules: {
      userAgent: "*",
      disallow: ["/api/", "/go/", "/private-media/", "/billing/", "/telegram/", "/*/accounts/", "/*/billing/", "/*/style-test/"],
    },
    sitemap: `${site.url}/sitemap.xml`,
  };
}
