# Nightly encrypted backups with restic: the database (pg_dump) and the uploaded photos.
FROM postgres:17-alpine
RUN apk add --no-cache restic curl tzdata
COPY backup.sh /usr/local/bin/backup
RUN chmod +x /usr/local/bin/backup
CMD ["backup", "schedule"]
