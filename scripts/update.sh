#!/usr/bin/env bash
# Update this installation to the code that is now in this folder, or go back to the version before it.
#
#   scripts/update.sh [options]            back up, verify the backup, build, migrate, start, check
#   scripts/update.sh rollback [options]   return to the version the last update replaced
#
#   --age-key FILE                 private key, when backups are encrypted (used to verify and restore, not stored)
#   --accept-unverified-backup     go on with an encrypted backup that cannot be checked without its key
#   --yes-restore                  do not ask before the pre-update backup takes the place of the database
#
# On failure it returns to the previous version by itself. It never deletes a volume, a backup or a database: when the
# database must go back too, the current one is renamed and kept. Same steps as scripts/update.ps1 (docs/RUNBOOK.md).
# ENV_FILE and COMPOSE_PROJECT_NAME work as for scripts/verify_compose.sh.
# Exit: 0 done, 1 failed and back on the previous version (or nothing was changed), 2 needs a person.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
ENV_FILE="${ENV_FILE:-.env}"; STATE=.update-state
MODE=update; AGE_KEY=""; ACCEPT=0; YES=0
while [ $# -gt 0 ]; do case "$1" in
  rollback) MODE=rollback ;;
  --age-key) AGE_KEY="${2:?--age-key needs a file}"; shift ;;
  --accept-unverified-backup) ACCEPT=1 ;;
  --yes-restore) YES=1 ;;
  *) sed -n '2,15p' "$0"; exit 1 ;;
esac; shift; done

compose() { docker compose --env-file "$ENV_FILE" "$@"; }
step() { printf '\n== %s\n' "$1"; }
stop() { printf '\nSTOPPED: %s\n' "$1" >&2; exit "${2:-1}"; }
KEY_MOUNT=(); KEY_ARG=()
if [ -n "$AGE_KEY" ]; then
  [ -f "$AGE_KEY" ] || stop "no such key file: $AGE_KEY"
  key_dir="$(cd "$(dirname "$AGE_KEY")" && (pwd -W 2>/dev/null || pwd))"
  KEY_MOUNT=(-v "$key_dir/$(basename "$AGE_KEY"):/age-key.txt:ro"); KEY_ARG=(/age-key.txt)
fi
# A one-off container of the version that was built last. It does not start or touch other services.
tool() { compose run --rm --no-deps -T ${KEY_MOUNT[@]+"${KEY_MOUNT[@]}"} backend "$@" </dev/null | tr -d '\r'; }
image_of() { docker inspect -f '{{.Config.Image}}' "$(compose ps -aq "$1" | head -1)"; }
layers() { docker image inspect -f '{{.RootFS.Layers}}' "$1"; }

healthy() {  # healthy EXPECTED_VERSION ("" = any)
  compose exec -T backend python -c "import json,sys,urllib.request as u; d=json.load(u.urlopen('http://localhost:8000/health',timeout=5)); sys.exit(d['status']!='ok' or sys.argv[1] not in ('any',d.get('version')))" "${1:-any}" </dev/null \
    && compose exec -T frontend wget -q -O /dev/null http://127.0.0.1/api/health </dev/null
}
start() { compose up -d --no-build --no-deps --wait backend && compose up -d --no-build --no-deps --wait frontend; }

by_hand() {
  cat >&2 <<EOF

The dashboard is stopped. Nothing was deleted. To go back to the previous version by hand:
  1. Its images are kept as ${BACKEND_IMAGE}:previous and ${FRONTEND_IMAGE}:previous.
  2. The backup taken before the update is ${BACKUP_FILE} (volume "backups", /app/backups).
  3. Run: scripts/update.sh rollback      (it asks before it changes the database)
EOF
  exit 2
}

go_back() {
  step "going back to version ${OLD_VERSION}"
  compose stop frontend backend
  local now; now="$(tool python -m app.backup revision)" || by_hand
  if [ "$now" != "$OLD_REVISION" ]; then
    echo "The database was changed by the update (schema $now, the previous version needs $OLD_REVISION)."
    echo "Going back puts the backup $BACKUP_FILE in its place. What was entered in the app after that backup will"
    echo "not be visible; the current database is kept beside it under another name."
    if [ "$YES" != 1 ]; then
      [ -t 0 ] || { echo "Not asked, because nobody is at the keyboard." >&2; by_hand; }
      read -r -p "Type RESTORE to go on: " answer
      [ "$answer" = RESTORE ] || by_hand
    fi
    local stamp; stamp="$(date +%Y%m%d%H%M%S)"
    tool python -m app.backup restore-new "/app/backups/$BACKUP_FILE" "restored_$stamp" ${KEY_ARG[@]+"${KEY_ARG[@]}"} || by_hand
    tool python -m app.backup swap "restored_$stamp" "replaced_$stamp" || by_hand
  fi
  docker tag "$BACKEND_IMAGE:previous" "$BACKEND_IMAGE" && docker tag "$FRONTEND_IMAGE:previous" "$FRONTEND_IMAGE" || by_hand
  start && healthy "" || by_hand
  mv "$STATE" "$STATE.undone"
  echo "Version $OLD_VERSION is running again."
  echo "This folder still holds the new files: put the previous ones back before the next 'docker compose up --build'."
}

# Without PHARMACY_TZ every docker compose command fails, so say first what to do.
[ -f "$ENV_FILE" ] || stop "$ENV_FILE is missing"
if [ -z "${PHARMACY_TZ:-}" ] && ! grep -Eq '^PHARMACY_TZ=[^[:space:]#]' "$ENV_FILE"; then
  stop "PHARMACY_TZ is not set in $ENV_FILE. Nothing was changed.
Add one line with the pharmacy's own time zone (an IANA name), for example:
  PHARMACY_TZ=Africa/Cairo
It must be the zone the pharmacy system records its sales in: with another one, sales land in the wrong day or shift.
Then run this script again, and afterwards use Admin > Data source > Check the connection, which compares the clocks."
fi

if [ "$MODE" = rollback ]; then
  [ -f "$STATE" ] || stop "there is no update to undo ($STATE is missing)"
  # values were written by this script; read them as text, do not run them
  get() { sed -n "s/^$1=//p" "$STATE" | tr -d '\r'; }
  OLD_VERSION="$(get OLD_VERSION)"; OLD_REVISION="$(get OLD_REVISION)"; BACKUP_FILE="$(get BACKUP_FILE)"
  BACKEND_IMAGE="$(get BACKEND_IMAGE)"; FRONTEND_IMAGE="$(get FRONTEND_IMAGE)"
  go_back
  exit 0
fi

step "check that the current version is running"
for svc in db backend frontend; do
  [ -n "$(compose ps -q --status running "$svc")" ] || stop "$svc is not running. Start the current version first: docker compose up -d"
done
BACKEND_IMAGE="$(image_of backend)"; FRONTEND_IMAGE="$(image_of frontend)"
OLD_VERSION="$(compose exec -T backend python -c "from app.version import VERSION; print(VERSION)" </dev/null 2>/dev/null | tr -d '\r')" || OLD_VERSION=unknown
NEW_VERSION="$(sed -n 's/^VERSION = "\(.*\)".*/\1/p' backend/app/version.py)"
echo "running: $OLD_VERSION, in this folder: $NEW_VERSION"
docker tag "$BACKEND_IMAGE" "$BACKEND_IMAGE:before-update"; docker tag "$FRONTEND_IMAGE" "$FRONTEND_IMAGE:before-update"
untag() { docker tag "$BACKEND_IMAGE:before-update" "$BACKEND_IMAGE"; docker tag "$FRONTEND_IMAGE:before-update" "$FRONTEND_IMAGE"; }
undo_build() { untag; stop "$1. The current version was not changed."; }

step "build the new version (the current one keeps running)"
compose build backend frontend || undo_build "the build failed"
# an unknown zone name would silently mean UTC
tool python -c "import os,zoneinfo; zoneinfo.ZoneInfo(os.environ['TZ'])" >/dev/null 2>&1 || undo_build "PHARMACY_TZ in $ENV_FILE is not a known time zone (example: Africa/Cairo)"
OLD_REVISION="$(tool python -m app.backup revision)" || undo_build "could not read the database"

if [ "$(layers "$BACKEND_IMAGE")$(layers "$FRONTEND_IMAGE")" = "$(layers "$BACKEND_IMAGE:before-update")$(layers "$FRONTEND_IMAGE:before-update")" ]; then
  untag; echo "This version is already running. Nothing to do."; exit 0
fi

step "back up and verify (the dashboard is closed from here on)"
reopen() { compose start frontend >/dev/null || true; undo_build "$1"; }
compose stop frontend
out="$(compose exec -T backend python -m app.backup run </dev/null | tr -d '\r')" || reopen "the backup failed"
BACKUP_FILE="$(printf '%s' "$out" | sed -n "s/.*'file_name': '\([^']*\)'.*/\1/p")"
[ -n "$BACKUP_FILE" ] || reopen "the backup failed"
echo "$out"
case "$BACKUP_FILE" in
  *.age) if [ -n "$AGE_KEY" ]; then tool python -m app.backup verify "/app/backups/$BACKUP_FILE" /age-key.txt || reopen "the backup could not be verified"
         elif [ "$ACCEPT" = 1 ]; then echo "NOT VERIFIED: the backup is encrypted and no key was given."
         else reopen "the backup is encrypted: give --age-key FILE, or --accept-unverified-backup"; fi ;;
  *) tool python -m app.backup verify "/app/backups/$BACKUP_FILE" || reopen "the backup could not be verified" ;;
esac

docker tag "$BACKEND_IMAGE:before-update" "$BACKEND_IMAGE:previous"; docker tag "$FRONTEND_IMAGE:before-update" "$FRONTEND_IMAGE:previous"
cat > "$STATE" <<EOF
OLD_VERSION=$OLD_VERSION
OLD_REVISION=$OLD_REVISION
BACKUP_FILE=$BACKUP_FILE
BACKEND_IMAGE=$BACKEND_IMAGE
FRONTEND_IMAGE=$FRONTEND_IMAGE
EOF
failed() { printf '\nFAILED: %s\n' "$1" >&2; compose logs --tail 30 backend >&2 || true; go_back; stop "the update failed ($1); the previous version is running"; }

step "migrate the database"
compose stop backend
tool alembic upgrade head || failed "the migration failed"

step "start and check version $NEW_VERSION"
start || failed "the new version did not start"
healthy "$NEW_VERSION" || failed "the health check failed"

step "done: version $NEW_VERSION is running"
echo "To return to $OLD_VERSION: scripts/update.sh rollback   (kept: its images and the backup $BACKUP_FILE)"
