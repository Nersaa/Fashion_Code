/** A paragraph, or a bulleted list. */
export type Block = string | string[];

/** `basis`: the laws a section rests on, shown as a small note under it instead of inside the text. */
export type Section = { id: string; title: string; basis?: string[]; body: Block[] };

export type LegalDoc = {
  /** When the text last changed (YYYY-MM-DD). Change it with every edit of the document. */
  updated: string;
  title: string;
  /** One line under the title: what the document is. */
  lead: string;
  /** "In short": the points a reader actually needs, in plain words. */
  summary: string[];
  intro: string[];
  /** The laws the intro rests on. */
  basis?: string[];
  sections: Section[];
  /** Number the sections and their paragraphs (1.1, 1.2 …), as a contract is. */
  numbered?: boolean;
};

export type LegalUi = {
  updated: string;
  basis: string;
  summary: string;
  contents: string;
  related: string;
  /** Shown while the seller's details aren't filled in the admin yet. */
  pendingNotice: string;
  pending: { seller: string; taxId: string; address: string; email: string };
};

export type LegalTexts = { ui: LegalUi; terms: LegalDoc; privacy: LegalDoc; refunds: LegalDoc };

