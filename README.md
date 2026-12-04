# Style & Identity Lab: a stylist's site and club

*Discover your identity through fashion.*

A site for one stylist. It is the shop window of the project: who the stylist is, free looks
with a link to every piece, what the closed club offers, the plans, one-off services and digital
products. The paid content itself lives in closed Telegram groups (Smart and Premium);
the site sells access to them.

The site speaks English, Russian and Ukrainian. The admin, where the stylist and the editor
upload content and the owner moderates it, is in English.

Payments are built but switched off until Stripe keys are added (see [Payments](#payments-switched-off-for-now)).
The Telegram part (bot, one-time invite links, removing members who don't renew) is the next stage.

## How the project works

1. A visitor sees a look on Instagram and follows the link to the site.
2. They get to know the stylist, browse the free looks and pick a plan.
3. They pay on the site (Stripe: card, Apple Pay, Google Pay).
4. They get a one-time personal invite link to the closed group. *(Telegram stage)*
5. Inside are all the looks and edits. If the subscription isn't renewed, the bot removes them. *(Telegram stage)*

### What is sold

| Kind (admin: Billing > Plans > Type) | Examples | On the site |
|---|---|---|
| Club subscription, opens groups (`club_tier`) | Smart (Smart group), Premium (Smart and Premium groups) | plan cards |
| Personal styling | Personal: test, wardrobe review, call, capsule, shopping, chat support | dark card |
| One-off service | piece check, event outfit, wardrobe review from photos, online consultation, season capsule, gift certificate | services table |
| Digital product | free style test, ARCHETYPE CODE, appearance type test, SMART WARDROBE, SEASONAL FASHION CODE, STYLE DNA PASSPORT | products table |

`price_from` shows a price as "from 15 €", `coming_soon` shows "Coming soon" instead of a buy button.
**Demo prices are placeholders**: the concept doesn't fix prices yet; set them in the admin.

### Looks

Each look has a tier:

- **Free**: open to everyone, with every piece, price and shop link.
- **Smart / Premium**: lives in the closed group. On the site it is a blurred teaser with
  "More in the closed group"; the HTML holds no pieces, links or photos, even for subscribers.
  Only staff (owner, editor) see the pieces on the site, to preview them.

## What's inside

| Part | Where |
|---|---|
| Looks and pieces, tiers, statuses `draft → in review → published / rejected` | `apps/lookbooks/models.py` |
| Author's workspace and moderation (Django admin, "Editor" group) | `apps/lookbooks/admin.py` |
| Shop links go through `/go/<id>/`: access check and click counter | `apps/lookbooks/views.py` |
| Piece photos live in private storage; locked looks' photos are served only to staff | `apps/lookbooks/views.py` → `private_media` |
| Stylist profile (name, photos, about text, social links) and screenshots (group posts, reviews) | `apps/pages/models.py`, admin: Pages |
| Home page sections: hero, about, free looks, club, plans, services, reviews, FAQ | `templates/pages/home.html` |
| Plans, services and products | `apps/billing/models.py`, `templates/partials/plans.html`, `services.html` |
| Stripe Checkout, Customer Portal, signed and idempotent webhooks | `apps/billing/services.py`, `views.py` |
| Email sign-up, sign-in, password reset, account page | `apps/accounts/` |
| Three languages: URLs, switcher, translated content with fallback | `apps/core/`, `locale/` |
| Legal pages: terms, privacy, refunds, cookies (drafts) | `templates/pages/legal_*.html` |
| Tests: payments, webhooks, access, moderation, languages, profile, admin (52) | `apps/*/tests.py` |

## Design

The look follows the agreed concept: an espresso and cream palette with copper accents,
calm and editorial.

- **Palette:** espresso `#1e1b18`, cream `#f6f2ed`, card `#fbf8f4`, line `#d8cfc3`,
  copper `#8a5a44`, sand `#c9a98f`, muted `#6f665d` / `#9a8f84`, tint `#efe6dd`.
- **Type:** Lora for headings and the italic slogan, Inter for text (Google Fonts, both with Cyrillic).
- **Motifs:** a dark header with a two-line brand, an arch-topped portrait in the hero with a copper
  rule under the slogan (the only animation), rounded bordered cards, a dark card for Personal,
  outlined pill tags, numbered steps with one highlighted row, blurred cards for locked looks.

Everything lives in `static/css/main.css`; colors and fonts are tokens at the top of the file.
Demo covers (`seed_demo`) are garment silhouettes on a hanger in the same palette.

## Content the stylist fills in

All in the admin, in up to three languages:

- **Pages > Stylist profile:** name, hero photo (portrait 4:5), "About me" photo and text,
  what sets the stylist apart, Instagram, TikTok, Telegram, contact email. Until a photo is
  uploaded the hero shows the S&I monogram.
- **Pages > Screenshots:** posts from the closed groups and client reviews (phone screenshots).
  The demo ones are grey placeholders named `sample-…`; replace them with real ones.
- **Lookbooks > Looks:** the looks and their pieces.
- **Billing > Plans:** names, descriptions, prices, "coming soon".

The brand name and slogan come from `.env` (`SITE_NAME`, `SITE_SLOGAN`).

## Languages

- Every public page exists in three versions: `/en/…`, `/ru/…`, `/uk/…`.
  The root `/` sends visitors to their browser language. The EN / RU / UA switcher in the header
  keeps them on the same page and remembers the choice in a cookie.
- The admin is always English (`apps/core/middleware.py`), whatever language the visitor picked.

### Content (looks, pieces, plans, profile)

Translatable fields have one column per language: `title_en`, `title_ru`, `title_uk` and so on.
Fill in as many languages as needed: an empty one falls back to a filled one
(order: current language, then EN, RU, UK). At least one title is required.
The URL slug is generated from the first filled title, with Cyrillic transliterated.

### Interface texts

Source strings are English, in templates (`{% translate %}`, `{% blocktranslate %}`) and Python (`gettext`).
GNU gettext isn't needed (handy on Windows): the project has its own command.

```powershell
.\.venv\Scripts\python.exe manage.py i18n_sync          # extract strings, update locale/*/django.po, compile .mo
.\.venv\Scripts\python.exe manage.py i18n_sync --check  # same, and fail if anything is untranslated
```

After changing texts: run `i18n_sync`, translate the strings it lists in
`locale/ru/LC_MESSAGES/django.po` and `locale/uk/LC_MESSAGES/django.po`, run it again to compile.
Commit both `.po` and `.mo` files. A test fails while any string is untranslated.

## Running on Windows

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # set SECRET_KEY and DEMO_PASSWORD
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo --users
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Site: http://127.0.0.1:8000, admin: http://127.0.0.1:8000/admin/

`seed_demo` creates the plans, services and products from the concept, 6 free and 3 locked looks,
a draft stylist profile and sample screenshots. `seed_demo --reset --users` recreates the demo
content from scratch (the profile is kept).
Test users from `seed_demo --users` (password = `DEMO_PASSWORD` from `.env`):
- `editor@demo.local`: editor, can create looks but not publish them;
- `member@demo.local`: member with an active Smart subscription.

Tests: `.\.venv\Scripts\python.exe manage.py test`

### With Docker

```powershell
docker compose up --build
```

Postgres plus Django under gunicorn, the same way it will run on a server.

## Roles

- **Owner (superuser):** sees everything, approves looks with the "Approve and publish" action
  or rejects them with a reason.
- **Editor:** in the admin, create a user, tick "Staff status" and add the "Editor" group
  (`manage.py setup_roles` creates it). The editor adds looks and pieces (photo, shop, price, link),
  edits the stylist profile and screenshots, and saves looks with "Send for review".
  Any edit of a published look sends it back for review.
  `EDITOR_AUTOPUBLISH=True` in `.env` turns moderation off.

## Payments (switched off for now)

With empty `STRIPE_SECRET_KEY` the plans are visible but checkout shows "Payments open soon"
and nothing is charged. To switch payments on (test mode is free):

1. Sign up at stripe.com. Test mode is on from the start.
2. Dashboard > Developers > API keys: copy `sk_test_...` into `STRIPE_SECRET_KEY`.
3. Product catalog: create the products and prices:
   - Smart and Premium: recurring, monthly;
   - Personal, the services and the digital products: one-off.

   Copy each `price_...` into the admin: **Billing > Plans > Stripe price ID**.
4. Settings > Billing > Customer portal: save the settings once (needed for "Manage payments and receipts").
5. Webhooks locally with the [Stripe CLI](https://docs.stripe.com/stripe-cli):
   ```powershell
   stripe login
   stripe listen --forward-to localhost:8000/billing/webhook/stripe/
   ```
   The CLI prints `whsec_...`: put it into `STRIPE_WEBHOOK_SECRET`.
6. Pay with the test card `4242 4242 4242 4242`, any future date, any CVC.

After a paid personal styling or one-off service the owner gets an email (`ADMIN_EMAILS`), and the
success page offers `BOOKING_URL` if it is set.

On the server: Dashboard > Developers > Webhooks, endpoint `https://your-domain/billing/webhook/stripe/`,
events `checkout.session.*`, `customer.subscription.*`, `charge.refunded`.

## Project layout

```
apps/core/        languages: content fallback, slugs, admin language, i18n_sync; template filters
apps/accounts/    users (email login), sign-up, account page
apps/lookbooks/   looks, pieces, clicks, admin and moderation, demo data
apps/billing/     plans, services, products, orders, subscriptions, Stripe
apps/pages/       stylist profile, screenshots, home, plans, legal pages
templates/        all templates; partials/ holds the shared pieces
static/css/       the whole design
locale/           ru and uk translations
```

## Next steps

1. **Telegram:** a bot that issues one-time personal invite links after payment, links a Telegram
   account to the site account, and removes members whose subscription has ended.
   Two groups: Smart and Premium (Premium opens both).
2. Real content from the stylist: photos, "About me" text, screenshots of posts and reviews, prices.
3. Final texts of the terms, privacy and refund policies (with an accountant or a lawyer).
4. Stripe keys and a full test payment.
5. Deploy: a VPS (Hetzner / OVH / Netcup, about 5–10 €/month), domain, nginx + Let's Encrypt,
   `PRIVATE_MEDIA_X_ACCEL=True` so nginx serves private photos, Postgres backups.
6. Email (SMTP, for example Brevo or Postmark) for password resets and notifications.
7. Digital products (style test and the methodology products) once their content is recorded.
