#!/usr/bin/env bash
# Checks the Docker stack with FAKE data: one-command start, login required, nginx proxy, backup and restore.
# Non-interactive. Needs Docker with Compose v2. On Windows run it from Git Bash.
# It touches only this project's containers and a throwaway database `restore_check`; it never runs `down -v`.
set -euo pipefail
cd "$(dirname "$0")/.."
# ENV_FILE and COMPOSE_PROJECT_NAME let a check run beside an existing stack without touching it.
ENV_FILE="${ENV_FILE:-.env}"
docker() {
  if [ "$1" = compose ]; then shift; MSYS_NO_PATHCONV=1 command docker compose --env-file "$ENV_FILE" "$@"
  else MSYS_NO_PATHCONV=1 command docker "$@"; fi
}   # Git Bash on Windows would otherwise rewrite /app/... paths
[ -f "$ENV_FILE" ] || { cp .env.example "$ENV_FILE"; echo "Created .env from .env.example (placeholders). Edit it for real use."; }
set -a; . "$(realpath "$ENV_FILE")"; set +a
export COMPOSE_PROFILES="${COMPOSE_PROFILES:-dev}"   # dev = the fake-data bootstrap service
PORT="${BACKEND_PORT:-8000}"; FRONT="${FRONTEND_PORT:-8080}"
PGU="${POSTGRES_USER:-companion}"
step() { printf '\n== %s\n' "$1"; }
fail() { echo "FAILED: $1"; docker compose logs --tail=40 backend bootstrap || true; exit 1; }

step "one command: build, start, load fake data, create the owner"
docker compose up -d --build --wait
curl -fs "localhost:$PORT/health" >/dev/null || fail "backend /health"
echo "backend /health: ok"
docker compose logs bootstrap | grep -E "skipped|created|Password" | sed 's/Password.*/Password: (see `docker compose logs bootstrap`)/' || true

step "login required"
code=$(curl -s -o /dev/null -w '%{http_code}' "localhost:$PORT/alerts/summary")
[ "$code" = "401" ] || fail "expected 401 without login, got $code"
echo "401 without a login: ok"
if [ -n "${DEV_OWNER_PASSWORD:-}" ]; then
  code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
    -d "{\"username\":\"${DEV_OWNER_USERNAME:-tester}\",\"password\":\"$DEV_OWNER_PASSWORD\"}" "localhost:$PORT/auth/login")
  [ "$code" = "200" ] || fail "owner login returned $code"
  echo "owner login: ok"
  jar=$(mktemp)
  curl -fs -c "$jar" -H 'Content-Type: application/json' -o /dev/null \
    -d "{\"username\":\"${DEV_OWNER_USERNAME:-tester}\",\"password\":\"$DEV_OWNER_PASSWORD\"}" "localhost:$PORT/auth/login"
  magic=$(curl -fs -b "$jar" "localhost:$PORT/reports/daily.pdf" | head -c 4)
  rm -f "$jar"
  [ "$magic" = "%PDF" ] || fail "daily report PDF"
  echo "daily report PDF: ok"
else
  echo "owner login: not checked (DEV_OWNER_PASSWORD is empty; the password was printed once by the bootstrap)"
fi

step "dashboard served by nginx and proxied API"
curl -fs "localhost:$FRONT/" | grep -qi "<div id=\"root\"" || fail "frontend index"
code=$(curl -s -o /dev/null -w '%{http_code}' "localhost:$FRONT/api/health"); [ "$code" = "200" ] || fail "nginx /api proxy ($code)"
echo "frontend and /api proxy: ok"

step "backup and restore into a throwaway database"
docker compose run --rm backend python -m app.backup run
FILE=$(docker compose run --rm backend sh -c 'ls -1 /app/backups | tail -1' | tr -d '\r')
docker compose exec -T db psql -U "$PGU" -d postgres -c "drop database if exists restore_check" -c "create database restore_check"
docker compose run --rm backend python -m app.backup restore "/app/backups/$FILE" \
  "postgresql://$PGU:${POSTGRES_PASSWORD:-change-me}@db:5432/restore_check"
docker compose exec -T db psql -U "$PGU" -d restore_check -c "select count(*) as items from item"
docker compose exec -T db psql -U "$PGU" -d postgres -c "drop database restore_check"

step "all checks passed"
echo "Stack is running. Stop it with: docker compose down   (add -v to also delete the data volumes)"
