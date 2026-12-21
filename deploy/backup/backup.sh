#!/bin/sh
# Backups of the site, run inside the backup container (deploy/docker-compose.yml):
#
#   backup schedule         keep running: every night at BACKUP_HOUR, on Sundays also `verify`
#   backup run              one copy now: the database and the photos, encrypted, off-site
#   backup verify           restores the newest copy into a scratch database and checks it
#   backup list             the copies there are
#   backup restore [ID] --yes
#                           puts a copy back: the database and the photos (ID from `list`, default
#                           the newest). Stop the site first: docker compose stop web scheduler
#
# Kept: 7 daily, 4 weekly and 3 monthly copies (about 3 months, as the privacy policy says).
set -eu

WORK=/work
STATE=/state
KEEP="--keep-daily 7 --keep-weekly 4 --keep-monthly 3"

say() { echo "$(date '+%Y-%m-%d %H:%M') $*"; }

# A message to the owner in Telegram (TELEGRAM_BOT_TOKEN, TELEGRAM_ALERTS_CHAT_ID from backend/.env)
tell() {
  if [ -n "${TELEGRAM_BOT_TOKEN:-}" ] && [ -n "${TELEGRAM_ALERTS_CHAT_ID:-}" ]; then
    curl -s -o /dev/null --max-time 20 "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
      --data-urlencode "chat_id=${TELEGRAM_ALERTS_CHAT_ID}" \
      --data-urlencode "text=${SITE_NAME:-Site} backups: $1" || true
  fi
}

need_settings() {
  if [ -z "${RESTIC_REPOSITORY:-}" ] || [ -z "${RESTIC_PASSWORD:-}" ]; then
    say "RESTIC_REPOSITORY and RESTIC_PASSWORD are not set in deploy/.env"
    exit 2
  fi
}

ensure_repository() {
  # A new, empty bucket is set up on the first run
  if ! restic cat config >/dev/null 2>&1; then
    say "setting up the backup storage"
    restic init
  fi
}

run() {
  need_settings
  ensure_repository
  rm -rf "$WORK" && mkdir -p "$WORK"
  say "dumping the database"
  pg_dump --format=custom --no-owner --file="$WORK/database.dump"
  say "sending the copy"
  restic backup --host site --tag nightly "$WORK" /data/media /data/private_media
  restic forget --host site --prune $KEEP
  rm -rf "$WORK"
  say "done"
}

verify() {
  need_settings
  scratch=restore_check
  rm -rf /restore && mkdir -p /restore
  say "restoring the newest copy"
  restic restore latest --host site --target /restore --include "$WORK"
  dropdb --if-exists "$scratch"
  createdb "$scratch"
  pg_restore --no-owner --dbname="$scratch" "/restore$WORK/database.dump"
  accounts=$(psql -d "$scratch" -tAc "select count(*) from accounts_user")
  looks=$(psql -d "$scratch" -tAc "select count(*) from lookbooks_lookbook")
  dropdb "$scratch"
  rm -rf /restore
  # Also reads back a part of the stored data, to catch damage in the bucket
  restic check --read-data-subset=5%
  photos=$(restic ls latest --host site /data/media /data/private_media 2>/dev/null | grep -c '^/data/' || true)
  say "ok: $accounts accounts, $looks looks, $photos photo files and folders"
  echo "$accounts accounts, $looks looks, $photos photo files and folders"
}

restore() {
  need_settings
  snapshot=latest
  sure=no
  for arg in "$@"; do
    case "$arg" in
      --yes) sure=yes ;;
      *) snapshot="$arg" ;;
    esac
  done
  if [ "$sure" != yes ]; then
    echo "This replaces the site's database and adds back the photos from copy '$snapshot'."
    echo "Stop the site first (docker compose stop web scheduler), then run: backup restore $snapshot --yes"
    exit 1
  fi
  rm -rf /restore && mkdir -p /restore
  restic restore "$snapshot" --host site --target /restore
  say "putting the database back"
  pg_restore --clean --if-exists --no-owner --dbname="$PGDATABASE" "/restore$WORK/database.dump"
  say "putting the photos back"
  cp -a /restore/data/media/. /data/media/
  cp -a /restore/data/private_media/. /data/private_media/
  rm -rf /restore
  say "restored. Start the site: docker compose up -d"
}

# Keeps running; once a day after BACKUP_HOUR makes a copy, on Sundays checks it. A failed copy is
# tried again an hour later, three times at most; the owner hears of the first copy, of failures and
# of each weekly check. Each step runs as its own process, so any failing command stops it.
schedule() {
  mkdir -p "$STATE"
  say "backups start daily at ${BACKUP_HOUR:-3}:00"
  while true; do
    today=$(date +%F)
    hour=$(date +%H | sed 's/^0//')
    if [ "${hour:-0}" -ge "${BACKUP_HOUR:-3}" ] && [ "$(cat "$STATE/done" 2>/dev/null)" != "$today" ]; then
      tries=$(cat "$STATE/tries.$today" 2>/dev/null || echo 0)
      if [ "$tries" -lt 3 ]; then
        echo $((tries + 1)) > "$STATE/tries.$today"
        if "$0" run > "$STATE/last.log" 2>&1; then
          cat "$STATE/last.log"
          [ -f "$STATE/done" ] || tell "the first copy is made and stored off-site."
          echo "$today" > "$STATE/done"
          rm -f "$STATE"/tries.*
          if [ "$(date +%u)" = 7 ]; then
            if "$0" verify > "$STATE/verify.log" 2>&1; then
              tell "weekly check passed, the newest copy restores: $(tail -n 1 "$STATE/verify.log")"
            else
              tell "the weekly check FAILED: the newest copy didn't restore. See: docker compose logs backup"
            fi
            cat "$STATE/verify.log"
          fi
        else
          cat "$STATE/last.log"
          if [ "$((tries + 1))" -ge 3 ]; then
            tell "tonight's copy FAILED three times. See: docker compose logs backup"
          fi
          sleep 3600
          continue
        fi
      fi
    fi
    sleep 600
  done
}

case "${1:-}" in
  schedule) schedule ;;
  run) run ;;
  verify) verify ;;
  list) need_settings; restic snapshots --host site ;;
  restore) shift; restore "$@" ;;
  *) sed -n '2,13p' "$0"; exit 1 ;;
esac
