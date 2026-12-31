#!/usr/bin/env bash
# Use a dedicated encrypted restic repository per deployment.
set -euo pipefail
: "${RESTIC_REPOSITORY:?configure offsite storage}" "${RESTIC_PASSWORD_FILE:?mount a password file}"
: "${PGDATABASE:?select the database using libpq environment variables}"
case "$RESTIC_REPOSITORY" in
  sftp:*|s3:*|rest:*|azure:*|gs:*|b2:*) ;;
  *) echo "Use a separate offsite repository" >&2; exit 2 ;;
esac
export PGCONNECT_TIMEOUT=8
restic backup --tag rumbo --stdin-filename rumbo.dump --stdin-from-command -- pg_dump --no-owner --no-acl -Fc
restic check
restic forget --tag rumbo --keep-hourly 48 --keep-daily 14 --keep-weekly 8 --keep-monthly 6
