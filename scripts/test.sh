#!/usr/bin/env bash
# Runs the backend tests against throwaway databases, inside Linux containers.
# Works on Windows too (from Git Bash), where the backup tool cannot run natively.
# Test files are split into groups that run at the same time, each with its own PostgreSQL container
# (the read-only login is shared by a whole server, so groups cannot share one).
# Creates and removes only its own containers and network (prefix pc-test). No volumes, no host ports.
# Usage: scripts/test.sh [pytest arguments]   (with arguments: one group, passed straight to pytest)
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
ROOT="$(pwd -W 2>/dev/null || pwd)"   # Windows path for the bind mount under Git Bash
RUN="pc-test-$$"; IMAGE=pc-backend-test; PW=throwaway-only; GROUPS_N="${TEST_GROUPS:-4}"
LOGS="$(mktemp -d)"

cleanup() {
  docker ps -aq --filter "name=^${RUN}-" | xargs -r docker rm -f >/dev/null 2>&1 || true
  docker network rm "$RUN" >/dev/null 2>&1 || true
  rm -rf "$LOGS"
}
trap cleanup EXIT

docker build -q --target base -t pc-backend-base ./backend >/dev/null
printf 'FROM pc-backend-base\nRUN pip install --no-cache-dir -q pytest httpx2\n' | docker build -q -t "$IMAGE" - >/dev/null
docker network create "$RUN" >/dev/null

group() {  # group NUMBER PYTEST_ARGS...
  local db="$RUN-db$1"; local n="$1"; shift
  docker run -d --name "$db" --network "$RUN" -e POSTGRES_PASSWORD="$PW" -e POSTGRES_USER=test \
    --tmpfs /var/lib/postgresql/data postgres:16 -c fsync=off >/dev/null
  for _ in $(seq 1 120); do docker exec "$db" pg_isready -h 127.0.0.1 -U test >/dev/null 2>&1 && break; sleep 0.5; done
  docker exec "$db" psql -q -U test -d postgres -c "create database companion_test" -c "create database fake_legacy_test"
  docker run --rm --name "$RUN-run$n" --network "$RUN" -v "$ROOT:/repo:ro" -w /repo/backend -e PYTHONDONTWRITEBYTECODE=1 \
    -e TEST_DATABASE_URL="postgresql+psycopg://test:$PW@$db:5432/companion_test" \
    -e TEST_LEGACY_ADMIN_URL="postgresql://test:$PW@$db:5432/fake_legacy_test" \
    -e TEST_LEGACY_RO_URL="postgresql://legacy_ro:$PW-ro@$db:5432/fake_legacy_test" \
    "$IMAGE" python -m pytest -p no:cacheprovider -q "$@"
}

if [ $# -gt 0 ]; then group 1 "$@"; exit; fi

files=(); for f in backend/tests/test_*.py; do files+=("tests/$(basename "$f")"); done
pids=()
for ((i = 0; i < GROUPS_N; i++)); do
  mine=(); for ((j = i; j < ${#files[@]}; j += GROUPS_N)); do mine+=("${files[$j]}"); done
  [ ${#mine[@]} -gt 0 ] || continue
  group "$i" "${mine[@]}" >"$LOGS/$i" 2>&1 & pids+=("$!")
done
failed=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then tail -1 "$LOGS/$i"; else failed=1; cat "$LOGS/$i"; fi
done
[ "$failed" = 0 ] && echo "ALL GROUPS PASSED" || { echo "SOME TESTS FAILED"; exit 1; }
