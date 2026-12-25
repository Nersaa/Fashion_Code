import createMiddleware from "next-intl/middleware";
import type { NextRequest } from "next/server";

import { routing } from "./i18n/routing";

const addLanguage = createMiddleware(routing);

/** Adds the language to the address (/ -> /uk/). The first visit opens in Ukrainian whatever the
 * browser's language is, as a Ukrainian seller's site has to; after that the visitor's own choice
 * is remembered (the NEXT_LOCALE cookie). To follow the browser's language again, drop the
 * `delete` line. */
export default function proxy(request: NextRequest) {
  request.headers.delete("accept-language");
  return addLanguage(request);
}

export const config = {
  // Everything except the paths Django answers (see next.config.ts) and files
  matcher: "/((?!api/|admin/|static/|media/|private-media/|go/|billing/mono/|telegram/webhook/|telegram/paid/|_next/|.*\\..*).*)",
};
