#!/usr/bin/env bash
# Restore into a newly created local drill database. Never reuse the source DB.
set -euo pipefail
: "${RESTIC_REPOSITORY:?}" "${RESTIC_PASSWORD_FILE:?}" "${DRILL_HOST:?use a separate PostgreSQL instance}"
export PGHOST="$DRILL_HOST"
unset PGDATABASE PGSERVICE PGHOSTADDR
name="rumbo_drill_$(date +%s)_$$"
createdb "$name"
trap 'dropdb "$name"' EXIT
restic dump --tag rumbo latest rumbo.dump | pg_restore --exit-on-error --no-owner --no-acl -d "$name"
psql -d "$name" -v ON_ERROR_STOP=1 -c 'SELECT count(*) FROM study_profile' -c 'SELECT count(*) FROM study_attempt'
