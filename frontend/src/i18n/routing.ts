import { defineRouting } from "next-intl/routing";

export const routing = defineRouting({
  locales: ["en", "ru", "uk"],
  defaultLocale: "uk", // where "/" leads, see src/proxy.ts
  localePrefix: "always",
});

export type Locale = (typeof routing.locales)[number];

/** Short labels for the header switcher. "UA" is what people expect to see for Ukrainian. */
export const LOCALE_LABELS: Record<Locale, { label: string; name: string }> = {
  en: { label: "EN", name: "English" },
  ru: { label: "RU", name: "Русский" },
  uk: { label: "UA", name: "Українська" },
};
