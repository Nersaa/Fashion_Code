import type { Metadata } from "next";
import { getLocale } from "next-intl/server";

import { LegalDocument } from "@/components/LegalDocument";
import { legalTexts } from "@/legal";

export async function generateMetadata(): Promise<Metadata> {
  return { title: legalTexts(await getLocale()).terms.title };
}

export default function TermsPage() {
  return <LegalDocument kind="terms" />;
}
