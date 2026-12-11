# Pharmacy Companion

A read-only companion that sits beside a pharmacy's existing system, syncs from its database into its own PostgreSQL database, and shows what needs action today. See `docs/SPEC.md` for the spec, `STATE.md` for progress and `AGENTS.md` for the rules.

Nothing in this repo ever writes to the legacy database.

## Layout
`backend/` FastAPI app and Alembic migrations, `frontend/` React dashboard (not started), `fake_legacy/` generated fake pharmacy data, `mappings/` per-pharmacy YAML mappings, `docs/` the spec.

## Run
```bash
cp .env.example .env        # then edit the password (keep DATABASE_URL in step)
docker compose up --build
curl localhost:8000/health  # {"status":"ok"}
```
The backend runs `alembic upgrade head` on start.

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

## Tests
They use real databases (no mocks). Needs a PostgreSQL where you may create databases `companion_test` and `fake_legacy_test`:
```bash
pip install -r backend/requirements-dev.txt
export TEST_DATABASE_URL=postgresql+psycopg://USER:PASS@HOST:PORT/companion_test
export TEST_LEGACY_ADMIN_URL=postgresql://USER:PASS@HOST:PORT/fake_legacy_test
export TEST_LEGACY_RO_URL=postgresql://legacy_ro:RO_PASS@HOST:PORT/fake_legacy_test
cd backend && python -m pytest
```
They cover the reconciliation check (synced sales total equals the source total), idempotent sync, the read-only login, and a failed sync being logged and visible.

## Migrations
```bash
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend alembic downgrade base
```

## Secrets
Real values live only in `.env`, which is git-ignored. `.env.example` has placeholders.
