# Pharmacy Companion

A read-only companion that sits beside a pharmacy's existing system, syncs from its database into its own PostgreSQL database, and shows what needs action today. See `docs/SPEC.md` for the spec, `STATE.md` for progress and `AGENTS.md` for the rules.

Nothing in this repo ever writes to the legacy database.

## Layout
`backend/` FastAPI app and Alembic migrations, `frontend/` React dashboard (not started), `fake_legacy/` generated fake pharmacy data (step 2), `mappings/` per-pharmacy YAML mappings, `docs/` the spec.

## Run
```bash
cp .env.example .env        # then edit the password (keep DATABASE_URL in step)
docker compose up --build
curl localhost:8000/health  # {"status":"ok"}
```
The backend runs `alembic upgrade head` on start.

## Migrations
```bash
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend alembic downgrade base
```

## Secrets
Real values live only in `.env`, which is git-ignored. `.env.example` has placeholders.
