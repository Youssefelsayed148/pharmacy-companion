#!/usr/bin/env bash
# Runs the backend tests against throwaway databases, inside Linux containers.
# Works on Windows too (from Git Bash), where the backup tool cannot run natively.
# Creates and removes only its own containers and network (prefix pc-test). No volumes, no host ports.
# Usage: scripts/test.sh [pytest arguments]
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
ROOT="$(pwd -W 2>/dev/null || pwd)"   # Windows path for the bind mount under Git Bash
NET=pc-test; DB=pc-test-db; IMAGE=pc-backend-test
PW=throwaway-only

cleanup() { docker rm -f "$DB" >/dev/null 2>&1 || true; docker network rm "$NET" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup

docker build -q -t pc-backend-base ./backend >/dev/null
printf 'FROM pc-backend-base\nRUN pip install --no-cache-dir -q pytest httpx2\n' | docker build -q -t "$IMAGE" - >/dev/null

docker network create "$NET" >/dev/null
docker run -d --name "$DB" --network "$NET" -e POSTGRES_PASSWORD="$PW" -e POSTGRES_USER=test \
  --tmpfs /var/lib/postgresql/data postgres:16 >/dev/null
for _ in $(seq 1 60); do docker exec "$DB" pg_isready -h 127.0.0.1 -U test >/dev/null 2>&1 && break; sleep 1; done
docker exec "$DB" psql -q -U test -d postgres -c "create database companion_test" -c "create database fake_legacy_test"

docker run --rm --network "$NET" -v "$ROOT:/repo:ro" -w /repo/backend \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -e TEST_DATABASE_URL="postgresql+psycopg://test:$PW@$DB:5432/companion_test" \
  -e TEST_LEGACY_ADMIN_URL="postgresql://test:$PW@$DB:5432/fake_legacy_test" \
  -e TEST_LEGACY_RO_URL="postgresql://legacy_ro:$PW-ro@$DB:5432/fake_legacy_test" \
  "$IMAGE" python -m pytest -p no:cacheprovider -q "$@"
