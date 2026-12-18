/** A paragraph, or a bulleted list. */
export type Block = string | string[];

export type Section = { id: string; title: string; body: Block[] };

export type LegalDoc = {
  title: string;
  /** One line under the title: what the document is. */
  lead: string;
  /** "In short": the points a reader actually needs, in plain words. */
  summary: string[];
  intro: string[];
  sections: Section[];
  /** Number the sections and their paragraphs (1.1, 1.2 …), as a contract is. */
  numbered?: boolean;
};

export type LegalUi = {
  updated: string;
  summary: string;
  contents: string;
  related: string;
  /** Shown while the seller's details aren't filled in the admin yet. */
  pendingNotice: string;
  pending: { seller: string; taxId: string; address: string; email: string };
};

export type LegalTexts = { ui: LegalUi; terms: LegalDoc; privacy: LegalDoc; refunds: LegalDoc };

/** The date of the current edition of all three documents. Change it with every edit of the texts. */
export const LEGAL_UPDATED = "2026-12-18";
