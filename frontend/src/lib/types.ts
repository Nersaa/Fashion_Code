// Shapes of the Django API answers (backend/apps/api/views.py and serializers.py).

/** `admin_url` only for staff: the admin's address is configurable (ADMIN_PATH) and not shown to others. */
export type User = { email: string; email_confirmed: boolean; is_staff: boolean; admin_url?: string };

export type Profile = {
  name: string;
  photo: string | null;
  about_photo: string | null;
  about_paragraphs: string[];
  points: string[];
  instagram_url: string;
  instagram_handle: string;
  tiktok_url: string;
  telegram_url: string;
  email: string;
  seller_name: string;
  seller_tax_id: string;
  seller_address: string;
};

export type Site = {
  name: string;
  /** The public address (SITE_URL), without a slash at the end */
  url: string;
  slogan: string;
  profile: Profile;
  user: User | null;
  payments_enabled: boolean;
};

export type Screenshot = { id: number; kind: string; image: string | null; caption: string };

/** A client's words */
export type Quote = { id: number; text: string; author: string };

export type Product = {
  slug: string;
  kind: "subscription" | "pass" | "personal" | "service" | "digital";
  name: string;
  tagline: string;
  features: string[];
  price: string | null;
  currency: string;
  price_from: boolean;
  price_note: string;
  is_free: boolean;
  is_featured: boolean;
  coming_soon: boolean;
  is_purchasable: boolean;
  is_digital: boolean;
  is_service: boolean;
};

export type Offer = {
  plans: Product[];
  personal: Product | null;
  services: Product[];
  services_from: string | null;
  digital: Product[];
};

export type LookCard = {
  slug: string;
  title: string;
  tier: string;
  tier_label: string;
  is_locked: boolean;
  season: string;
  season_label: string;
  cover: string | null;
  items_count: number;
};

export type LookDetail = LookCard & {
  description: string;
  status: string;
  status_label: string;
  is_published: boolean;
};

export type LookItem = {
  id: number;
  title: string;
  shop: string;
  price: string | null;
  currency: string;
  image: string | null;
  go_url: string;
};

export type Home = {
  open_looks: LookCard[];
  locked_looks: LookCard[];
  posts: Screenshot[];
  reviews: Screenshot[];
  quotes: Quote[];
  offer: Offer;
};

export type LooksPage = {
  results: LookCard[];
  page: number;
  num_pages: number;
  count: number;
  season: string;
  access: string;
  seasons: { value: string; label: string }[];
};

export type LookPage = { look: LookDetail; can_see: boolean; items: LookItem[]; more: LookCard[] };

export type ContactMethod = "telegram" | "whatsapp";

export type ProductPage = {
  product: Product;
  consent_label: string;
  payments_enabled: boolean;
  /** Services: the buyer says where the stylist should write to them */
  needs_contact: boolean;
  /** The contact given last time (or the linked Telegram), to fill the field with */
  contact: { method: ContactMethod; value: string } | null;
};

export type TelegramStatus = {
  /** The channel is set up (invites work) */
  enabled: boolean;
  /** The bot is set up: any account can link its Telegram */
  bot_enabled: boolean;
  linked: boolean;
  username: string;
  in_channel: boolean;
  /** Services: the same button passes the buyer's Telegram to the stylist */
  orders_enabled: boolean;
  has_order: boolean;
};

export type PaymentStatus = {
  paid: boolean;
  product: { name: string; is_service: boolean; opens_style_test: boolean } | null;
  /** Services: "WhatsApp +380 …", where the stylist will write */
  contact: string;
  has_access: boolean;
  access_until: string | null;
  booking_url: string;
  email: string;
  telegram: TelegramStatus;
};

export type Account = {
  email: string;
  has_access: boolean;
  access_until: string | null;
  subscriptions: { name: string; is_active: boolean; current_period_end: string | null; cancel_at_period_end: boolean }[];
  orders: {
    name: string;
    amount: string | null;
    currency: string;
    status: string;
    status_label: string;
    paid_at: string | null;
  }[];
  /** `name` is empty for a staff preview */
  style_tests: { id: number; name: string; done: boolean; result: string; answered: number; total: number }[];
  can_cancel: boolean;
  /** Staff accounts are removed by the owner in the admin */
  can_delete: boolean;
  telegram: TelegramStatus;
};

export type TestQuestion = {
  id: number;
  section: string;
  text: string;
  /** In an order of their own for every person; which type each one counts for is never sent */
  options: { id: number; text: string }[];
  /** The option chosen earlier */
  answer: number | null;
};

export type TypeText = { key: string; name: string; motto: string; description: string; code: string; advice: string };

export type StyleTestResult = TypeText & {
  completed_at: string;
  scores: { name: string; count: number; is_close: boolean }[];
  total: number;
  /** Three or more close types: the texts of each */
  parts: TypeText[];
  looks: LookCard[];
  channel: { has_access: boolean; plan: Product | null; telegram: TelegramStatus };
};

/** `is_preview`: staff trying the test without buying it */
export type StyleTestPage =
  | { state: "none"; product: Product | null }
  | { state: "open"; id: number; is_preview: boolean; questions: TestQuestion[] }
  | { state: "done"; id: number; is_preview: boolean; result: StyleTestResult };
