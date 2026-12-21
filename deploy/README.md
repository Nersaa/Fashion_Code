# Putting the site on a server

Everything runs in Docker on one small VPS:

| Container | What it does |
|---|---|
| `caddy` | HTTPS (Let's Encrypt, renewed by itself), `http://` → `https://`, `www.` → the main address; sends Django's paths to Django and the rest to the site; serves public photos |
| `frontend` | the Next.js site |
| `web` | Django under gunicorn: the API, the admin, payments, the bot's webhook |
| `scheduler` | the regular jobs: Telegram cleanup hourly, mono check and data cleanup nightly (`manage.py run_schedule`) |
| `db` | Postgres |
| `backup` | nightly encrypted copies of the database and photos to storage outside the server; a weekly restore test |

Only Caddy is reachable from the internet (80 and 443). The database and Django have no open port.

## 1. Server and domain

1. A VPS with Ubuntu 24.04, 2 GB of memory or more (Hetzner CX22, Netcup, OVH: about 5 €/month).
   When ordering, add your SSH public key (`ssh-keygen -t ed25519` makes one if you have none).
2. At the domain's DNS: an `A` record for the domain and one for `www`, both to the server's IP.

## 2. Prepare the server (once)

```sh
scp deploy/server-setup.sh root@SERVER_IP:
ssh root@SERVER_IP
sh server-setup.sh deploy       # the username to work as
```

It installs updates and turns on automatic security updates (restarting at 05:30 when one needs it),
creates the user with your key, turns off password and root sign-in over SSH, opens only ports 22,
80 and 443, installs Docker, keeps logs for 30 days and adds swap on small servers.
**Keep that window open** and check `ssh deploy@SERVER_IP` from a second one before closing it.

Docker's published ports bypass the `ufw` firewall: that's why only Caddy publishes any.

## 3. Get the code and fill in the settings

```sh
ssh deploy@SERVER_IP
git clone https://github.com/<you>/<repo>.git site && cd site
cp deploy/.env.example deploy/.env && nano deploy/.env
cp backend/.env.example backend/.env && nano backend/.env
```

For a private repository, add a read-only deploy key: `ssh-keygen -t ed25519` on the server, the
`.pub` file into the repository's Settings > Deploy keys, then clone with the `git@github.com:` address.

`deploy/.env`: the domain, the database password, the admin's address, the backup storage (step 6).

`backend/.env`, on top of what you have locally:

| Setting | Value |
|---|---|
| `SECRET_KEY` | new, 50+ random characters: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `MONOBANK_TOKEN` | the live token from the monobank business cabinet |
| `TELEGRAM_*` | as locally, plus `TELEGRAM_WEBHOOK_SECRET` (any long random string) and `TELEGRAM_ALERTS_CHAT_ID` (your own ID: ask @userinfobot, then press Start in the bot) |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | the mail service (step 8) |
| `ADMIN_EMAILS` | where Django sends error emails |

`DEBUG`, `DATABASE_URL`, `SITE_URL`, `ALLOWED_HOSTS`, `ADMIN_PATH`, `CACHE_URL` and
`CLIENT_IP_HEADER` come from `deploy/docker-compose.yml` and `deploy/.env`: leave them out of
`backend/.env`.

## 4. Start

```sh
cd deploy
docker compose up -d --build          # the first build takes a few minutes
docker compose ps                     # all "running", web "healthy"
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py setup_roles
docker compose exec web python manage.py telegram_bot --set-webhook
docker compose exec web python manage.py telegram_bot --check
```

Open `https://<domain>/` and `https://<domain>/<ADMIN_PATH>/`: the first sign-in to the admin asks you
to add the authenticator app. From then on the bot tells you about every sign-in to the admin.

mono's payment webhook goes to `https://<domain>/billing/mono/` by itself.

## 5. Watching it

- **Errors.** Any server error reaches you in Telegram (`TELEGRAM_ALERTS_CHAT_ID`): what failed and
  where, the same error once per 15 minutes.
- **Is the site up.** A free uptime monitor (UptimeRobot or Better Stack) checking
  `https://<domain>/api/health/` every 5 minutes; it answers `{"status": "ok"}` while the database
  answers. Let it alert you by Telegram or email.
- **Logs.** `docker compose logs -f web` (or `caddy`, `scheduler`, `backup`).

## 6. Backups

Every night at `BACKUP_HOUR` the `backup` container dumps the database, takes the photos (public and
private) and sends them, encrypted with `RESTIC_PASSWORD`, to the storage in `RESTIC_REPOSITORY`. It
keeps 7 daily, 4 weekly and 3 monthly copies. On Sundays it restores the newest copy into a scratch
database and reads back part of the stored data, then tells you in Telegram how many accounts and
looks the copy holds. If a night's copy fails three times, you hear about it too.

Storage: a private bucket at Backblaze B2 or Hetzner Object Storage (a few cents a month at this
size), with an application key limited to that bucket. In `deploy/.env`:

```sh
RESTIC_REPOSITORY=s3:https://s3.eu-central-003.backblazeb2.com/<bucket>
RESTIC_PASSWORD=<long random string>
AWS_ACCESS_KEY_ID=<key id>
AWS_SECRET_ACCESS_KEY=<key>
```

**Save `RESTIC_PASSWORD` in your password manager.** Without it no copy can be read, by anyone.

After filling it in, make the first copy and test it:

```sh
docker compose up -d backup
docker compose exec backup backup run
docker compose exec backup backup verify
docker compose exec backup backup list
```

### Restoring

On the same server (for example after a bad change in the admin):

```sh
docker compose stop web scheduler frontend
docker compose exec backup backup list                  # pick a copy, or use the newest
docker compose exec backup backup restore <ID> --yes
docker compose up -d
```

On a new server: steps 2–3 with the same `deploy/.env` and `backend/.env`, then
`docker compose up -d db backup`, `docker compose exec backup backup restore latest --yes` and
`docker compose up -d --build`. Point the DNS records at the new IP.

## 7. Updating the site

```sh
cd ~/site && git pull
cd deploy && docker compose up -d --build
```

Migrations run by themselves when `web` starts.

## 8. Email from the domain

For password reset links and receipts from an address on the domain (`hello@<domain>`), use a
sending service (Brevo, Postmark or Resend), put its SMTP settings into `backend/.env`, and add the
DNS records it gives you:

| Record | Why |
|---|---|
| SPF (`TXT` on the domain, `v=spf1 include:… ~all`) | names the servers allowed to send for the domain |
| DKIM (`TXT` or `CNAME`, from the service) | signs each email, so it can't be forged |
| DMARC (`TXT` on `_dmarc`, start with `v=DMARC1; p=none; rua=mailto:you@<domain>`) | what receivers do with forged mail; after a few weeks without problems, `p=quarantine` |

Only one SPF record may exist: if the domain already has one (from mail hosting), add the service's
`include:` to it. Check with `docker compose exec web python manage.py sendtestemail you@example.com`
and with mail-tester.com (aim for 9/10 or more).
