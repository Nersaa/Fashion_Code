# FASHION CODE: a stylist's site and club

*The art of making an impression.*

A site for one stylist. It is the shop window of the project: who the stylist is, free looks
with a link to every piece, what the closed club offers, the plans, one-off services and digital
products. The paid content itself lives in one closed Telegram channel; the site sells access
to it with one subscription, Smart.

The site speaks English, Russian and Ukrainian. The admin, where the stylist and the editor
upload content and the owner moderates it, is in English.

**Proprietary.** © 2026 Mykyta Kostiukov, all rights reserved. The code is public to show the
author's work: you may read it and run it locally to evaluate it, but copying, reusing or hosting
any part of it needs written permission. See [License](#license).

Two parts:

- **`frontend/`**: the public site, Next.js 16 with TypeScript (App Router, React Server Components).
- **`backend/`**: Django. It keeps the data, the admin, a JSON API for the site,
  payments (plata by mono), the Telegram bot and the protected photos.

The repository root only holds what concerns both: `docker-compose.yml`, the Python virtual
environment (`.venv/`), this README and the license.

```
browser ──> Next.js :3000 ──── pages are rendered here, data comes from /api/
                │
                └─ /api/, /admin/, /media/, /private-media/, /go/, /static/,
                   /billing/mono/, /telegram/webhook/, /telegram/paid/    ──> Django :8000
```

The browser only talks to the site's own address. Next.js passes those paths on to Django, so the
session and CSRF cookies are first-party and no CORS setup is needed.

Payments run on plata by mono from monobank ([Payments](#payments)); a Telegram bot lets subscribers into the channel
and removes them when the subscription ends ([Telegram channel](#telegram-channel)).

## How the project works

1. A visitor sees a look on Instagram and follows the link to the site.
2. They get to know the stylist, browse the free looks and pick a plan.
3. They pay on the site (plata by mono: card, Apple Pay, Google Pay).
4. On the payment page (or later in their account) they press "Get the link in Telegram". Our bot
   ties their Telegram account to the site account and sends a personal invite to the closed channel.
5. Inside are all the looks and edits. If the subscription isn't renewed, the bot removes them.

### What is sold

| Kind (admin: Billing > Plans > Type) | Examples | On the site |
|---|---|---|
| Subscription, opens the Telegram channel | Smart, 15 € a month | plan card |
| Personal styling | IMAGE STRATEGY | dark card |
| One-off service | VISUAL DNA, WARDROBE AUDIT, PERSONAL SHOPPING, SPECIAL OCCASION | services table |
| Digital product | STYLE DNA 2027 test, style archetypes test (coming soon) | products table |

`price_from` shows a price as "from 15 €", `coming_soon` shows "Coming soon" instead of a buy button.

The names, texts and prices are in `backend/apps/pages/content.py`, together with the stylist's
"About me". They reach a database in two ways:

- `seed_demo` fills an empty one (with demo looks);
- `load_content` updates an existing one: it lists the changes, `load_content --apply` writes them.
  Plans that are no longer sold are hidden, not deleted. Edits made to these plans and texts in the
  admin are overwritten; photos, looks, reviews, the seller's details and orders are not touched.

### The style test

STYLE DNA 2027, the stylist's own test: 20 questions, five answers each, one answer is one point for
one of five types (romantic, dramatic, gamine, natural, classic).

- **Access.** Any plan with "opens the style test" ticked gives one attempt per paid order. The buyer
  finds it in their account, in the email after payment and at `/<lang>/style-test/`. Answers are saved
  one by one, the result is counted once. A refund closes the test.
- **Counting** (`backend/apps/quiz/scoring.py`, on the server): the types that got as many answers as the
  leader or one fewer are "close". One close type is a plain result, two are one of ten pairs, three or
  more a multi-faceted type with the description of each. The answers are shuffled, and the site
  never sends which type an answer counts for.
- **After the result**: looks marked as suiting the type and the way to the closed channel. Subscribers
  see the way in, everyone else the subscription.
- **In the admin** (Style test): questions, result texts, and who got what. "Let them take the test
  again" opens it anew. In Lookbooks > Looks, "Suits the types" decides which looks show up.
- **Preview.** Staff open `/<lang>/style-test/` without buying and can take it again and again.
- **To start selling:** Billing > Plans > "STYLE DNA 2027 test": set the price, untick "coming soon".

The questions and texts come with `migrate` (`backend/apps/quiz/content.json`), the plan with `seed_demo`.

### Looks

Each look has a tier:

- **Free**: open to everyone, with every piece, price and shop link.
- **Smart**: lives in the closed channel. On the site it is a blurred teaser with
  "More in the closed channel"; the API answer holds no pieces, links or photos, even for subscribers.
  Only staff (owner, editor) see the pieces on the site, to preview them.

## What's inside

| Part | Where |
|---|---|
| Public pages: home, looks, plans, legal pages, sign-in, account, checkout | `frontend/src/app/[locale]/` |
| Shared page parts: header, footer, look card, plans, services table, forms | `frontend/src/components/` |
| JSON API the pages read and post to (session sign-in, CSRF on every POST) | `backend/apps/api/` |
| Looks and pieces, tiers, statuses `draft → in review → published / rejected` | `backend/apps/lookbooks/models.py` |
| Author's workspace and moderation (Django admin, "Editor" group) | `backend/apps/lookbooks/admin.py` |
| Shop links go through `/go/<id>/`: access check and click counter | `backend/apps/lookbooks/views.py` |
| Piece photos live in private storage; locked looks' photos are served only to staff | `backend/apps/lookbooks/views.py` → `private_media` |
| Stylist profile (name, photos, about text, social links) and screenshots (channel posts, reviews) | `backend/apps/pages/models.py`, admin: Pages |
| Home page sections: hero, about, free looks, club, plans, services, reviews, FAQ | `frontend/src/app/[locale]/page.tsx` |
| Style test: questions, counting, result texts, attempts | `backend/apps/quiz/`, `frontend/src/components/StyleTest.tsx`, `StyleResult.tsx` |
| Plans, services and products | `backend/apps/billing/models.py`, `frontend/src/components/Plans.tsx`, `Services.tsx` |
| plata by mono payment page, monthly subscription, signed and idempotent webhooks | `backend/apps/billing/monobank.py`, `services.py`, `views.py` |
| Telegram bot: account linking, invites by join request, removal when access ends | `backend/apps/telegram/` |
| Email sign-up, sign-in, password reset, account page | `backend/apps/accounts/`, `backend/apps/api/views.py`, `frontend/src/components/AuthForms.tsx` |
| Confirming the email: after sign-up a link comes to the address. Nothing is locked until it is opened; the account and the checkout remind of it, and a typo in the address can be corrected there | `backend/apps/accounts/confirmation.py`, `frontend/src/components/EmailNotice.tsx` |
| Links shared in messengers show a picture (an open look shows its own photo), the icon, `robots.txt`, `sitemap.xml` | `frontend/src/lib/share.ts`, `frontend/src/app/` (`[locale]/opengraph-image.png`, `icon.png`, `robots.ts`, `sitemap.ts`) |
| Three languages: URLs and switcher (next-intl), site texts, translated content with fallback | `frontend/src/i18n/`, `frontend/messages/`, `backend/apps/core/` |
| Legal pages: public offer, privacy policy, refund rules (texts in `frontend/src/legal/`), cookies; the seller's details come from **Pages > Stylist profile > Seller**; the consent ticked at checkout is kept with the order | `frontend/src/legal/`, `frontend/src/components/LegalDocument.tsx` |
| Buying a service asks where the stylist should write (Telegram or WhatsApp on the site, Telegram in the bot; a username or a phone number with its country); it goes to the stylist's Telegram report, the admin and the buyer's confirmation email | `backend/apps/billing/forms.py`, `frontend/src/components/BillingForms.tsx`, `frontend/src/lib/phone.ts`, `backend/apps/telegram/menu.py` |
| Deleting an account: members do it themselves with their password: subscription and access end, the bot removes them from the channel, personal data is erased, payment records stay 3 years without the email. `manage.py delete_account <email>` does the same for a request by email; `manage.py export_account <email>` prints a copy of a person's data when they ask for one; `manage.py cleanup_data` (daily) applies the privacy policy's terms | `backend/apps/accounts/privacy.py`, `frontend/src/components/DeleteAccount.tsx` |
| Tests: API, payments, webhooks, Telegram access, moderation, languages, profile, admin, the bot's menu, ending subscriptions, rate limits, two-step admin sign-in, confirming the email, deleting accounts, the data cleanup, alerts, the job schedule, the style test (236) | `backend/apps/*/tests.py` |

## Design

The look follows the agreed concept: an espresso and cream palette with copper accents,
calm and editorial.

- **Palette:** espresso `#1e1b18`, cream `#f6f2ed`, card `#fbf8f4`, line `#d8cfc3`,
  copper `#8a5a44`, sand `#c9a98f`, muted `#6f665d` / `#9a8f84`, tint `#efe6dd`.
- **Type:** Lora for headings and the italic slogan, Inter for text, both with Cyrillic. The font files
  are served by the site itself (`next/font`), so visitors' browsers never contact Google.
- **Motifs:** a dark header with the brand, an arch-topped portrait in the hero with a copper
  rule under the slogan (the only animation), rounded bordered cards, a dark card for the main
  personal service,
  outlined pill tags, numbered steps with one highlighted row, blurred cards for locked looks.

Everything lives in `frontend/src/styles/main.css`; colors and fonts are tokens at the top of the file.
Covers and profile photos are resized by Next.js (`next/image`); photos of pieces in paid looks are
not, because Django serves them only to signed-in staff.
Demo covers (`seed_demo`) are garment silhouettes on a hanger in the same palette.

## Content the stylist fills in

All in the admin, in up to three languages:

- **Pages > Stylist profile:** name, hero photo (portrait 4:5), "About me" photo and text,
  what sets the stylist apart, Instagram, TikTok, Telegram, contact email. Until a photo is
  uploaded the hero shows the FC monogram. `load_content` also takes
  `hero.jpg` and `about.jpg` from `backend/media/profile/` if the profile has no photos.
- **Pages > Reviews:** clients' words, shown as quotes. A review stays hidden until "visible" is ticked:
  do it once the client has agreed.
- **Pages > Screenshots:** posts from the closed groups and client reviews (phone screenshots).
  `load_content` also takes reviews from `backend/media/screens/reviews/`, in the order of the file names.
  The demo ones are grey placeholders named `sample-…`; replace them with real ones.
- **Lookbooks > Looks:** the looks and their pieces.
- **Style test:** questions and result texts.
- **Billing > Plans:** names, descriptions, prices, "coming soon".

The brand name comes from `backend/.env` (`SITE_NAME`), the slogan in three languages from
`backend/apps/core/brand.py` (`SITE_SLOGAN` in `.env` replaces it). After changing them run
`manage.py telegram_bot --set-profile` once: it writes the name and the description to the bot's
profile in Telegram. The icon and the link picture are `frontend/src/app/icon.png`, `apple-icon.png`,
`favicon.ico` and `[locale]/opengraph-image.png`.

## Languages

- Every public page exists in three versions: `/en/…`, `/ru/…`, `/uk/…`.
  The root `/` opens in Ukrainian on the first visit, whatever the browser's language is (a Ukrainian
  seller's site has to), and in the visitor's last language after that (`frontend/src/proxy.ts`).
  For an audience abroad, share links with `/en/`. The EN / RU / UA switcher in the header keeps
  visitors on the same page and remembers the choice in a cookie.
- The site asks the API in the page's language (`X-Language` header), so looks, plans, the profile,
  form errors and emails come back in that language.
- The admin is always English (`backend/apps/core/middleware.py`), whatever language the visitor picked.

### Content (looks, pieces, plans, profile)

Translatable fields have one column per language: `title_en`, `title_ru`, `title_uk` and so on.
Fill in as many languages as needed: an empty one falls back to a filled one
(order: current language, then EN, RU, UK). At least one title is required.
The URL slug is generated from the first filled title, with Cyrillic transliterated.

### Interface texts

**Site texts** (headings, buttons, FAQ, legal pages) live in `frontend/messages/en.json`, `ru.json` and
`uk.json`, one key per text. Plurals and links inside a sentence use the ICU format, for example
`{count, plural, one {# piece} other {# pieces}}` and `<link>refund policy</link>`.
A test checks that the three files have the same keys and placeholders.

**Django texts** (form errors, API messages, emails, the bot) are English strings in Python
(`gettext`) and in `backend/templates/registration/password_reset_email.html`.
GNU gettext isn't needed (handy on Windows): the project has its own command.

```powershell
cd backend
..\.venv\Scripts\python.exe manage.py i18n_sync          # extract strings, update locale/*/django.po, compile .mo
..\.venv\Scripts\python.exe manage.py i18n_sync --check  # same, and fail if anything is untranslated
```

After changing texts: run `i18n_sync`, translate the strings it lists in
`backend/locale/ru/LC_MESSAGES/django.po` and `backend/locale/uk/LC_MESSAGES/django.po`, run it again to compile.
Commit both `.po` and `.mo` files. A test fails while any string is untranslated.

## Running on Windows

You need Python 3.14 and Node.js 22 or newer. Two terminals: one for Django, one for the site.

Django (first terminal, from the repository root; all Django commands run in `backend/`):

```powershell
py -3.14 -m venv .venv          # in the repository root
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # set SECRET_KEY and DEMO_PASSWORD
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_demo --users
..\.venv\Scripts\python.exe manage.py createsuperuser
..\.venv\Scripts\python.exe manage.py runserver
```

The site (second terminal):

```powershell
cd frontend
npm install
npm run dev
```

Site: http://localhost:3000, admin: http://localhost:3000/admin/

From a phone on the same Wi-Fi, open the "Network" address that `npm run dev` prints, e.g.
http://192.168.1.3:3000. After switching to another network restart both servers: they learn the
computer's address at the start. Links in emails and the way back from mono still lead to `SITE_URL`
(`backend/.env`). The site finds Django at `http://127.0.0.1:8000`; set `DJANGO_URL` in the environment
if it runs elsewhere.

`seed_demo` creates the plans, services and products, 3 free and 3 locked looks,
the stylist profile and sample screenshots. `seed_demo --reset --users` recreates the demo
content from scratch (the profile is kept).
Test users from `seed_demo --users` (password = `DEMO_PASSWORD` from `backend/.env`):
- `editor@demo.local`: editor, can create looks but not publish them;
- `member@demo.local`: member with an active Smart subscription.

Checks:

```powershell
cd backend; ..\.venv\Scripts\python.exe manage.py test; cd ..   # Django: API, payments, access, admin, translations
cd frontend; npm run lint; npx tsc --noEmit; npm run build
```

### With Docker

```powershell
docker compose up --build
```

Postgres, Django under gunicorn and the Next.js site, the same way they will run on a server.
Open http://localhost:3000.

## Roles

- **Owner (superuser):** sees everything, approves looks with the "Approve and publish" action
  or rejects them with a reason.
- **Editor:** in the admin, create a user, tick "Staff status" and add the "Editor" group
  (`manage.py setup_roles` creates it). The editor adds looks and pieces (photo, shop, price, link),
  edits the stylist profile and screenshots, and saves looks with "Send for review".
  Any edit of a published look sends it back for review.
  `EDITOR_AUTOPUBLISH=True` in `backend/.env` turns moderation off.

## Payments

Payments go through [plata by mono](https://monobank.ua/api-docs/acquiring) (monobank acquiring):
the seller is a Ukrainian sole trader (ФОП) or company with a monobank business account, buyers pay
by card from any country, Apple Pay or Google Pay. Prices are charged in their currency from the
admin (EUR); mono credits the seller's account in hryvnias.

With an empty `MONOBANK_TOKEN` the plans are visible but checkout shows "Payments open soon" and
nothing is charged. To switch payments on:

1. **Test token.** Open [api.monobank.ua](https://api.monobank.ua/), sign in with the monobank app
   (scan the QR code) and copy the test token. Put it into `MONOBANK_TOKEN` in `backend/.env` and restart
   Django. With it any card number that passes the Luhn check works (e.g. `4242 4242 4242 4242`,
   any future date, any CVV) and no money moves.
2. **Live token.** The business cabinet [web.monobank.ua](https://web.monobank.ua/): plata by mono >
   the shop > API / integration. Swap it into `MONOBANK_TOKEN` when going live; payments are then real.
3. Prices come from the admin (**Billing > Plans**): there is nothing to create in mono. A plan with
   a price of 0 or marked "coming soon" can't be bought.
4. Before going live, check with mono support that the shop accepts payments in EUR (and the monthly
   subscriptions in EUR) and cards issued abroad.

How it works:

- "Pay" makes an Order (one-time) or a Subscription with our own `order_id` and asks mono for a
  payment page: an invoice (`/api/merchant/invoice/create`) or a monthly subscription
  (`/api/merchant/subscription/create`, `interval=1m`). mono answers with `pageUrl`, a plain link, so
  the bot uses it too. The invoice ID / subscription ID is kept with the order.
- mono charges the card every month by itself (its "1m" is 30 days). "Paid until" is mono's next
  charge date (or a month after the latest successful charge if mono doesn't give one); access stays
  open 3 days past it unless the subscription was cancelled. Right after paying mono needs up to half
  a minute to confirm a subscription; the "thank you" page checks again by itself meanwhile.
- In EUR the buyer sees the price in euros and is charged the hryvnia equivalent at mono's rate.
- mono posts every change to `/billing/mono/`, signed in the `X-Sign` header (ECDSA over SHA-256,
  checked with mono's public key from `/api/merchant/pubkey`, cached for a day). An invoice webhook
  is acted on directly; for a subscription the site asks mono for its status and charges. Each result
  is stored once in **Billing > mono payments**, so a repeated webhook changes nothing.
- The "thank you" page (and `/telegram/paid/` for the bot) asks mono about the order itself, so
  access opens at once even when the webhook is late. Locally mono can't reach your computer (no
  webhook address is even sent then), so this is how payments arrive in development;
  `manage.py mono_sync` asks about unfinished payments and overdue renewals and closes payment pages
  left unpaid for 2 days. The Telegram cleanup also asks mono before removing anyone.
- A member cancels in their account (**Cancel subscription**): mono stops charging
  (`/api/merchant/subscription/edit`, `action=cancel`), access lasts until "Paid until". A stopped
  subscription can't be restarted: to come back they subscribe again.
- Refunds are made in the mono business cabinet; a refunded one-time payment comes back as
  `reversed` and its access ends. For a refunded subscription month use **Cancel subscription now**
  below.

On the server `SITE_URL/billing/mono/` must reach Django (or set `MONOBANK_WEBHOOK_URL`). The
`scheduler` container runs `manage.py mono_sync` and `cleanup_data` nightly and `telegram_cleanup`
hourly (`manage.py run_schedule`, see [deploy/README.md](deploy/README.md)).

Checked with the test token (2026-12-18): invoices and subscriptions in EUR (`ccy=978`) are
accepted, and a test subscription went through end to end. Still unseen: the body of the
subscription webhooks (the docs don't show it; the site only reads `subscriptionId` from it and asks
mono for the rest), which needs a public address.

After a paid personal styling or one-off service the stylist gets a Telegram message with the
contact the buyer gave ([Paid services in Telegram](#paid-services-in-telegram)), the owner gets an email
(`ADMIN_EMAILS`), and the success page offers `BOOKING_URL` if it is set.

### Ending someone's subscription

No need to open the mono cabinet: in the admin, **Users** (or **Subscriptions**), tick the person, pick an
action and confirm on the next page:

- **Cancel subscription now and remove from the Telegram channel**: mono stops charging, access
  ends, the bot removes the member from the channel and tells them;
- **Cancel subscription at the end of the paid period**: mono stops charging, access lasts until
  “Paid until”, then the bot removes them.

Money isn't refunded by these actions; refunds are made in the mono business cabinet (the member
then loses access too). A user with an active subscription can't be deleted: deleting would leave
mono charging and the person in the channel, so cancel first.

## Email

Emails carry confirmation links after sign-up, payment confirmations, password reset links (the site:
"Forgot your password?") and alerts to `ADMIN_EMAILS`.
They go out in the language the visitor used on the site. By default they are only printed to the
console. To send them for real, set the SMTP block in `backend/.env` (see `.env.example`):

- before there is a domain: a separate Gmail account for the project with an app password
  (`smtp.gmail.com`, port 587), up to about 500 emails a day;
- with a domain: Brevo, Postmark or Resend, sending from an address on the domain (add the SPF and
  DKIM records they give, so emails don't land in spam).

Check with `python manage.py sendtestemail someone@example.com`. If the mail server fails, the site
still answers and the error is logged.

## Telegram channel

How a member gets in:

1. After payment the site shows "Get the link in Telegram" (also in the account). It opens
   `t.me/<bot>?start=<code>`; the code is one-time and valid for an hour.
2. The bot reads the member's Telegram ID from that `/start` message, ties it to the site account
   and sends a personal invite link to the channel, valid for 24 hours.
3. The link only *asks* to join. The bot approves the request if that Telegram account belongs to
   a member with active access, declines anyone else, and revokes the link. A forwarded link is useless.
4. When access ends (cancelled, unpaid, refunded), the bot removes the member (ban + unban, so they
   can come back after paying again) and tells them how to renew. This happens right after mono
   reports it, and once a day from `manage.py telegram_cleanup`, which asks mono first.

Setup:

1. @BotFather: create the bot, put the token into `TELEGRAM_BOT_TOKEN`.
2. Make the bot an administrator of the channel with the rights **Invite users via link** and
   **Ban users**.
3. Post anything in the channel, then run `manage.py telegram_bot --check`. It lists the chats the
   bot sees: put the channel's ID (`-100…`) into `TELEGRAM_CHAT_ID` and run `--check` again; it checks
   the bot's rights.
4. Run the bot:
   - locally: nothing to do, `manage.py runserver` runs the bot too (long polling; it also removes
     expired members hourly). To run it on its own instead, set `TELEGRAM_POLL_WITH_RUNSERVER=False`
     and start `python manage.py telegram_bot`; only one copy may poll at a time;
   - on the server: set `TELEGRAM_WEBHOOK_SECRET` and run `manage.py telegram_bot --set-webhook` once
     (Telegram then posts to `https://your-domain/telegram/webhook/`); the `scheduler` container
     runs `manage.py telegram_cleanup` hourly.

The admin shows who is linked and who is in the channel: **Telegram channel > Telegram members**.

### The bot's menu and paying in Telegram

The bot has a menu (Telegram's menu button and `/menu`): **My subscription** (until when, renewal,
purchases, a new link to the channel), **Plans and services** and **Site and contacts**.
Any other message gets a short answer with the same buttons, and the stylist's username if
`TELEGRAM_STYLIST_USERNAME` is set: nobody reads that chat.

Plans open by section (the channel, personal styling, one-off services). Each plan has a card with
the price, what's included and the terms. A member whose Telegram is linked to a site account
presses **I accept, pay**: the bot makes a mono payment page for that account, the same as the
site does, and shows a button to it. After paying, mono sends the buyer to `/telegram/paid/`,
which checks the payment with mono and sends them back to the bot. For the subscription the bot
sends the link to the channel at once; services are reported as below. A Telegram that isn't linked
yet gets a link to the plan's page on the site.

For personal styling and one-off services the bot first asks which Telegram the stylist should write
to (WhatsApp is offered only on the site: in the bot the buyer is already in Telegram). This one (its
current @username) and the last one given take one press; another one is typed into the chat: a
username or a phone number with the country code. There is no payment page without a contact, and
after paying the buyer hears where the stylist will write. While the bot waits for the answer, the
question is kept in the cache, so on a server `CACHE_URL` must be one that all workers share (see
Security).

Any signed-in account can link its Telegram: without a purchase the account page shows
**Connect Telegram**, and after the same one-time `/start` link the bot offers the plans to pay
right there. The channel invite still needs active access.

Telegram's own payments aren't used: digital goods there must be paid in Telegram Stars, and
payments would split between two providers.

### Paid services in Telegram

1. A personal styling or one-off service is paid. The bot posts to `TELEGRAM_ORDERS_CHAT_ID`:
   order number, service, amount, the contact given before paying, email, a link to the order in the
   admin and the buyer's Telegram if their account is already linked.
2. Otherwise the success page (and the account) shows "Contact the stylist in Telegram". It is the
   same one-time `/start` link as for the channel. When the buyer opens it, the bot posts their
   @username to the stylist and tells the buyer the stylist will write to them. The username comes
   from Telegram itself, so it can't be mistyped.
3. A buyer without a Telegram username can't be written to first. If `TELEGRAM_STYLIST_USERNAME` is
   set, the bot asks them to write to the stylist and gives a button for it.

Setup: the stylist presses Start in the bot (or creates a private group with the bot), sends
`/chatid` there and puts the answer into `TELEGRAM_ORDERS_CHAT_ID`. `TELEGRAM_ORDERS_LANGUAGE` sets
the language of these posts (`ru` by default). `manage.py telegram_bot --check` shows where they go.

## Security

- **The admin** asks for two things: the password, then a 6-digit code from an authenticator app on
  the phone (Google Authenticator, Microsoft Authenticator, 1Password). The first sign-in shows a QR
  code to add the app (`backend/apps/core/admin_site.py`). Lost phone:
  `manage.py reset_2fa <email>`, then the next sign-in shows a new QR code. `ADMIN_2FA=False` turns the
  code off (never on a server).
- **The admin's address** is `ADMIN_PATH` (default `admin`). On a server pick one that is hard to guess,
  the same for Django (`backend/.env`) and the site (the frontend's environment), e.g. `studio-k7f3q`.
  Only staff see the link to it.
- **Wrong passwords.** 10 wrong passwords for one email lock it for 15 minutes, on the site and in the
  admin alike, even for the right password (`backend/apps/accounts/backends.py`). With the visitor's
  address known, 30 wrong passwords from one address lock it too.
- **Other limits** (`backend/apps/core/ratelimit.py`): 10 sign-ups per address an hour, 3 reset emails per
  account and 10 per address an hour (over the limit the answer stays "sent", so nobody learns who has
  an account), 5 confirmation emails per account an hour, 10 payment pages per member in 10 minutes, on
  the site and in the bot together. The answer is 429 with `Retry-After`.
- **The visitor's address.** Requests reach Django through Next.js, so Django only trusts the header
  named in `CLIENT_IP_HEADER`, and only a proxy that overwrites it may set it: on the server Caddy
  sets `X-Real-IP` (`deploy/Caddyfile`, `CLIENT_IP_HEADER=X-Real-IP`). Without it only the
  per-account limits work.
- **Counters** live in the cache (`CACHE_URL`). On a server with several gunicorn workers use a shared one:
  `dbcache://django_cache` (Docker does `createcachetable` on start) or Redis.
- **Headers.** The site's pages send a Content-Security-Policy (everything from the site itself, no
  frames, no foreign scripts), `X-Frame-Options: DENY`, `nosniff`, a strict referrer policy,
  a Permissions-Policy and, in production, HSTS (`frontend/next.config.ts`). Django sends its own for
  the admin and the API; with `DEBUG=False` cookies are HTTPS-only and HSTS is on (`HSTS_SECONDS`).
- **SECRET_KEY.** With `DEBUG=False` Django refuses to start with the default or a short key.
- **Alerts.** With `TELEGRAM_ALERTS_CHAT_ID` (your own Telegram ID) the bot tells you about every server
  error (the same one once per 15 minutes), every sign-in to the admin with its address, and the
  backups (`backend/apps/core/alerts.py`). `/api/health/` answers `{"status": "ok"}` while the
  database does, for an uptime monitor.
- **The server** (`deploy/`): HTTPS only, only ports 22, 80 and 443 open, SSH with keys only,
  automatic security updates, logs kept 30 days, nightly encrypted off-site backups with a weekly
  restore test. See [deploy/README.md](deploy/README.md).
- Also: CSRF on every POST, mono and Telegram webhooks are checked by signature and secret,
  passwords are hashed, protected photos are served only to staff, card data never reaches the site.

## Project layout

```
frontend/                 the public site (Next.js, TypeScript)
  src/app/[locale]/       pages, one folder per address
  src/components/         header, footer, cards, plans, forms
  src/lib/                API client, types of the API answers, money and date formats
  src/i18n/, proxy.ts     languages in the address, switcher
  src/styles/main.css     the whole design
  messages/               site texts in en, ru, uk
backend/                  Django: data, admin, API, payments, the bot
  manage.py, requirements.txt, Dockerfile, .env.example
  config/                 settings, URLs
  apps/api/               JSON API for the site
  apps/core/              languages: content fallback, slugs, admin and API language, i18n_sync
  apps/accounts/          users (email login), sign-up form
  apps/lookbooks/         looks, pieces, clicks, shop redirects, admin and moderation, demo data
  apps/quiz/              the style test: questions, counting, results
  apps/billing/           plans, services, products, orders, subscriptions, plata by mono
  apps/telegram/          the bot: account linking, channel invites, removal when access ends,
                          paid services reported to the stylist
  apps/pages/             stylist profile, screenshots
  templates/registration/ the password reset email
  locale/                 ru and uk translations of the Django texts
docker-compose.yml        Postgres, Django, the bot and the site together, locally
.github/workflows/        checks on every push: tests, translations, migrations, the site's build
deploy/                   the server: Caddy (HTTPS), compose file, backups, setup script, guide
```

## Next steps

1. Real content from the stylist: photos, "About me" text, screenshots of posts and reviews, prices.
2. Legal texts: fill in the seller (admin > Stylist profile > Seller) and the contact email, and have a lawyer check the offer, privacy policy and refund rules before going live.
3. plata by mono: the stylist's ФОП opens the shop in the monobank business cabinet; test with the test token, then the live one.
4. Deploy: a VPS (Hetzner / OVH / Netcup, about 5 €/month) and a domain, step by step in
   [deploy/README.md](deploy/README.md).
5. Email from an address on the domain (Brevo, Postmark or Resend), see [Email](#email).
6. Style test: the stylist checks the Ukrainian and English texts, sets the price and marks the looks by type.
7. The other digital products once their content is recorded.

## License

Proprietary: © 2026 Mykyta Kostiukov, all rights reserved. [LICENSE](LICENSE) has the full terms.
In short, anyone may read the code and run it on their own computer to evaluate the author's work
(for example when hiring); nobody may copy, change, publish, host or reuse any part of it without
the author's written permission. People the author brings in to work on it may use it only for that
work. Open-source libraries keep their own licences, and the stylist's photos, texts and name
belong to their owners.
