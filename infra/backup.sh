#!/usr/bin/env bash
# One file with the whole database. Usage: backup.sh <folder>, settings: DB_* as in .env.
set -euo pipefail
umask 077

folder=$1
keep_days=${BACKUP_KEEP_DAYS:-14}
file="$folder/tizm-$(date +%Y%m%d-%H%M%S).dump"

export PGHOST=$DB_HOST PGPORT=$DB_PORT PGUSER=$DB_USER PGPASSWORD=$DB_PASSWORD
trap 'rm -f "$file.part"' EXIT

pg_dump --format=custom --no-owner --file="$file.part" "$DB_NAME"
# A broken file must not look like a backup.
pg_restore --list "$file.part" | grep "TABLE DATA public ledger_entry" > /dev/null
mv "$file.part" "$file"

# Copies on the same disk do not help when the disk is lost. An rclone remote: "r2:tizm".
if [[ -n "${BACKUP_REMOTE:-}" ]]; then
    rclone copy "$file" "$BACKUP_REMOTE"
fi

# Old ones go only after a new one has succeeded.
find "$folder" -name 'tizm-*.dump' -mtime "+$keep_days" -delete
echo "$file $(stat --format=%s "$file") bytes"
