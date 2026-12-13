#!/usr/bin/env bash
# Run this ONCE on a machine with Docker. It was written without a Docker daemon, so it has never been run.
# It starts the stack with FAKE data, checks the main parts, and tears down only what it created.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example (placeholders). Edit it for real use."; }
PORT="${BACKEND_PORT:-8000}"; FRONT="${FRONTEND_PORT:-8080}"
step() { printf '\n== %s\n' "$1"; }
fail() { echo "FAILED: $1"; docker compose logs --tail=40 backend || true; exit 1; }

step "build and start"
docker compose up --build -d db legacy_db backend frontend
for i in $(seq 1 60); do curl -fs "localhost:$PORT/health" >/dev/null && break; sleep 2; done
curl -fs "localhost:$PORT/health" >/dev/null || fail "backend /health"

step "fake legacy data and a first sync"
docker compose run --rm fake_legacy_tools python /fake_legacy/generate.py generate
docker compose run --rm backend python -m app.sync delta
docker compose run --rm backend python -m app.sync rules

step "owner account (you will be asked for a password, 10+ characters)"
docker compose run --rm -it backend python -m app.auth create-owner owner

step "login required"
code=$(curl -s -o /dev/null -w '%{http_code}' "localhost:$PORT/alerts/summary")
[ "$code" = "401" ] || fail "expected 401 without login, got $code"
echo "401 without a login: ok"

step "dashboard served by nginx and proxied API"
curl -fs "localhost:$FRONT/" | grep -qi "<div id=\"root\"" || fail "frontend index"
code=$(curl -s -o /dev/null -w '%{http_code}' "localhost:$FRONT/api/health"); [ "$code" = "200" ] || fail "nginx /api proxy ($code)"
echo "frontend and /api proxy: ok"

step "backup and restore into a throwaway database"
docker compose run --rm backend python -m app.backup run
FILE=$(docker compose run --rm backend sh -c 'ls -1 /app/backups | tail -1' | tr -d '\r')
docker compose exec -T db psql -U "${POSTGRES_USER:-companion}" -d postgres -c "drop database if exists restore_check" -c "create database restore_check"
docker compose run --rm backend python -m app.backup restore "/app/backups/$FILE" \
  "postgresql://${POSTGRES_USER:-companion}:${POSTGRES_PASSWORD:-change-me}@db:5432/restore_check"
docker compose exec -T db psql -U "${POSTGRES_USER:-companion}" -d restore_check -c "select count(*) as items from item"
docker compose exec -T db psql -U "${POSTGRES_USER:-companion}" -d postgres -c "drop database restore_check"

step "all checks passed"
echo "Stack is running. Stop it with: docker compose down   (add -v to also delete the data volumes)"
