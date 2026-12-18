import type { Metadata } from "next";
import { getLocale } from "next-intl/server";

import { LegalDocument } from "@/components/LegalDocument";
import { legalTexts } from "@/legal";

export async function generateMetadata(): Promise<Metadata> {
  return { title: legalTexts(await getLocale()).privacy.title };
}

export default function PrivacyPage() {
  return <LegalDocument kind="privacy" />;
}
