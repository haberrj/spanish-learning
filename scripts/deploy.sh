#!/usr/bin/env bash
# Run from a checked-out revision on the target host.
set -euo pipefail
case "${1:-}" in staging|production) stage="$1";; *) echo 'Choose staging or production' >&2;exit 2;; esac
: "${ENV_FILE:?absolute path to the deployment env file}" "${RUMBO_IMAGE:?tested image digest}"
[[ "$RUMBO_IMAGE" =~ @sha256:[0-9a-f]{64}$ ]]
grep -qx "RUMBO_ENV=$stage" "$ENV_FILE"
export COMPOSE_PROJECT_NAME="rumbo-$stage" RUMBO_IMAGE ENV_FILE
files=(-f deploy.yml)
if [[ -n "${RUMBO_SECRET_PATH:-}" ]]; then
  [[ "$RUMBO_SECRET_PATH" = /* && -f "$RUMBO_SECRET_PATH" ]]
  files+=(-f deploy.secrets.yml)
fi
compose(){ docker compose --env-file "$ENV_FILE" "${files[@]}" "$@"; }
compose config -q
compose pull
compose run --rm --no-deps web python manage.py check --deploy --fail-level ERROR
compose run --rm --no-deps web python manage.py verify_release --before-migrate
compose run --rm --no-deps web python manage.py migrate --plan
if [[ "$stage" == production ]]; then
  scripts/backup.sh
fi
compose stop worker web
compose run --rm --no-deps web python manage.py migrate --noinput
compose run --rm --no-deps web python manage.py verify_release
compose up --wait -d
compose exec -T worker python manage.py shell -c 'from study.operations import worker_ok; raise SystemExit(0 if worker_ok() else 1)'
