#!/bin/sh
# Nightly database backup. Run from the repo folder on the VPS, from cron:
#   15 3 * * * cd /srv/kinsenas && ./deploy/backup.sh >> backups/backup.log 2>&1
# Keeps 14 days. Copy backups/ off the server too: a backup on the same disk dies with the disk.
set -eu
mkdir -p backups
file="backups/kinsenas-$(date +%Y-%m-%d).sql.gz"
docker compose -f compose.yaml -f compose.prod.yaml exec -T db \
  pg_dump -U kinsenas --clean --if-exists kinsenas | gzip > "$file.tmp"
mv "$file.tmp" "$file"  # only a finished dump gets the real name
find backups -name 'kinsenas-*.sql.gz' -mtime +14 -delete
echo "$(date -Is) backed up to $file"
