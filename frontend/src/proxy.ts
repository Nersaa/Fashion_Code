import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Adds the language to the address (/ -> /en/) and remembers the visitor's choice.
export default createMiddleware(routing);

export const config = {
  // Everything except the paths Django answers (see next.config.ts) and files
  matcher: "/((?!api/|admin/|static/|media/|private-media/|go/|billing/webhook/|telegram/webhook/|telegram/paid/|_next/|.*\\..*).*)",
};
