# Pharmacy Companion

A read-only companion that sits beside a pharmacy's existing system, syncs from its database into its own PostgreSQL database, and shows what needs action today. See `docs/SPEC.md` for the spec, `STATE.md` for progress and `AGENTS.md` for the rules.

Nothing in this repo ever writes to the legacy database.

## Layout
`backend/` FastAPI app and Alembic migrations, `frontend/` React dashboard (Vite, TypeScript, Tailwind v4), `fake_legacy/` generated fake pharmacy data, `mappings/` per-pharmacy YAML mappings, `docs/` the spec.

## Quick start (development, FAKE data, one command)
```bash
cp .env.example .env     # set random passwords; set PHARMACY_TZ, and COMPOSE_PROFILES=dev (and DB_HOST_PORT=5433 if port 5432 is taken)
docker compose up -d --build --wait
```
With the `dev` profile, a one-shot `bootstrap` service loads the fake legacy data, syncs, computes alerts and creates the owner `tester`. It skips whatever already exists, so running the command again is safe. Open `http://localhost:8080`. The password is `DEV_OWNER_PASSWORD` from `.env`, or a random one printed once by `docker compose logs bootstrap`. A real pharmacy install does not enable the profile: `docker compose up -d --build db backend frontend` (see `docs/PILOT.md`). Stop with `docker compose down`; add `-v` only to wipe the data.

## Run
```bash
cp .env.example .env        # then edit the passwords (keep the URLs in step); see Quick start above
docker compose up -d --build --wait
curl localhost:8000/health  # {"status":"ok"}
```
The backend runs `alembic upgrade head` on start. The dashboard is served by the `frontend` service at `http://localhost:${FRONTEND_PORT:-8080}` (nginx; it proxies `/api/` to the backend). Daily PDF reports are written to the `reports` volume.

## Fake legacy database
A second PostgreSQL (`legacy_db`) holds FAKE data only. The app reads it with the read-only login `legacy_ro`.
```bash
docker compose up -d legacy_db
docker compose run --rm fake_legacy_tools python /fake_legacy/generate.py generate        # fill it
docker compose run --rm fake_legacy_tools python /fake_legacy/generate.py simulate        # add new sales
docker compose run --rm fake_legacy_tools python /fake_legacy/generate.py late-changes    # edit, delete, return
```
The generator refuses any database whose name does not start with `fake_legacy`.

## Sync
With `SYNC_ENABLED=true` the backend polls the legacy database (every 15 s in opening hours, every 5 min at night, with backoff on errors) and runs a nightly 7-day reconciliation. Manual runs:
```bash
docker compose run --rm backend python -m app.sync delta
docker compose run --rm backend python -m app.sync reconcile
curl localhost:8000/sync/status   # state: ok | late | failing | never
```
The mapping file is `mappings/fake_legacy.yaml`. Every run is recorded in the `sync_run` table.

## Alerts (Phase 2)
Rules turn the synced data into alerts: expiry (expired, 30, 60, 90 days, with value at risk and likely unsold), shortages with suggested reorder quantities, and dead stock. Settings (`lead_time_days`, `cover_days`, `dead_stock_days`, `rate_window_days`) live in the `settings` table; the defaults are placeholders.
```bash
docker compose run --rm backend python -m app.sync rules
curl "localhost:8000/alerts?kind=expiry"      # ranked by value at risk
curl localhost:8000/alerts/summary
curl localhost:8000/orders/suggestions        # draft orders per supplier
curl -o order.csv localhost:8000/orders/export.csv
```
See `docs/REPORT_PHASE_1_2.md` for what exists, results on the fake data, and known limits.

## Dashboard (Phase 3)
Screens: Home, Expiry center, Orders, Stock, Daily report, plus the assistant (four fixed questions answered from backend queries, no language model), the item drawer, and the Ctrl+K palette. Light and dark themes (remembered per browser), phone layout with a bottom tab bar, installable PWA.
```bash
cd frontend && npm install
npm run dev        # http://localhost:5173, proxies /api to localhost:8000
npm run build      # type-check and production build
```
Live updates arrive over server-sent events (`GET /events`). API shapes are in `docs/API.md`. Settings with no assumed value (`currency`, `daily_target`, `owner_name`, `pharmacy_name`, `report_hour`) are edited through `PUT /settings`; until set, amounts show as plain numbers and names as `[Owner name]` and `[Pharmacy name]`.
See `docs/REPORT_PHASE_3.md` for what exists, how it was checked, and known limits.

## Money screens (Phase 4)
Closing (blind cash count per shift), Credit (customer balances with ageing), and Supplier dues (due and overdue, invoices and payments). All of it is typed into the companion; nothing is written to the legacy database, and mistakes are corrected by voiding an entry, not deleting it. During an open shift no endpoint reveals the expected cash; it is computed only when the count is submitted. Endpoints are in `docs/API.md` ("Phase 4"). See `docs/REPORT_PHASE_4.md`.

## Telegram and the free-text assistant (Phase 5, optional)
Both are off until configured in `.env` (placeholders in `.env.example`).
- **Telegram:** set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. The daily summary and PDF are sent after the daily report; the Report screen has a "Send to Telegram" button. Sends are logged in `notification_log`.
- **Free-text questions (Arabic or English):** set `AI_ENABLED=true` and `ANTHROPIC_API_KEY`. The model can only call seven fixed read-only functions (no SQL, no writes, customers as totals without names), and every question is logged in `assistant_run`. Real pharmacy figures are sent to the model service only when you switch this on; keep it off until the owner agrees.
- **Arabic UI:** language switch in the top bar (right-to-left). The Arabic text is a first draft that needs review by a native speaker.
- Invoice reading from photos is NOT built (waits for the owner's written agreement).
See `docs/REPORT_PHASE_5.md`.

## Login, roles, backups (Phase 6)
Everything except `/health` needs a login. Roles: cashier (Home, Expiry, Stock, Closing), pharmacist (also Orders, Credit, Supplier dues, Report), owner (also voids, Settings, Users, Activity log, Backups, Telegram). The recorded actor is always the logged-in user. The first owner is created on the command line, with no default password:
```bash
docker compose run --rm -it backend python -m app.auth create-owner OWNER_NAME
```
`AUTH_REQUIRED=false` is for local development only. A nightly backup (03:00) writes a `pg_dump` copy into the `backups` volume; failures show as a banner and in Admin. Restore into a new, empty database: `python -m app.backup restore FILE DATABASE_URL`. Orders export to CSV or Excel. Install, phone access, day-one tests and restore steps are in `docs/PILOT.md`; `scripts/verify_compose.sh` checks the Docker stack (start, login, nginx proxy, backup and restore). See `docs/REPORT_PHASE_6.md`.

## Backup safety and assistant caps (Phase 7)
Optional: `BACKUP_AGE_RECIPIENT` encrypts backups with `age` (keep the private key offline), `BACKUP_COPY_HOST_DIR` makes a second copy on a USB drive or share. Free-text assistant questions are capped per person per day (Admin > Settings). The cashier no longer sees order totals in assistant answers. See `docs/REPORT_PHASE_7.md` and `docs/PILOT.md`.

## Tests
They use real databases (no mocks). Needs a PostgreSQL where you may create databases `companion_test` and `fake_legacy_test`:
```bash
pip install -r backend/requirements-dev.txt
export TEST_DATABASE_URL=postgresql+psycopg://USER:PASS@HOST:PORT/companion_test
export TEST_LEGACY_ADMIN_URL=postgresql://USER:PASS@HOST:PORT/fake_legacy_test
export TEST_LEGACY_RO_URL=postgresql://legacy_ro:RO_PASS@HOST:PORT/fake_legacy_test
cd backend && python -m pytest
```
They cover the reconciliation check (synced sales total equals the source total), idempotent sync, the read-only login, a failed sync being logged and visible, and the money logic of the rules (value at risk, expiry windows, likely unsold, reorder quantities, dead-stock cutoff).

## Migrations
```bash
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend alembic downgrade base
```

## Secrets
Real values live only in `.env`, which is git-ignored. `.env.example` has placeholders.
