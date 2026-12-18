import { en } from "./en";
import { ru } from "./ru";
import type { LegalTexts } from "./types";
import { uk } from "./uk";

const TEXTS: Record<string, LegalTexts> = { en, ru, uk };

export function legalTexts(locale: string): LegalTexts {
  return TEXTS[locale] ?? en;
}

export type LegalKind = "terms" | "privacy" | "refunds";
