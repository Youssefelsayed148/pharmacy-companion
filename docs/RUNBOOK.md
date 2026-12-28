# Install and operate (dedicated installation, one pharmacy)

Use with `docs/CONNECTOR_CHECKLIST.md` (before) and `docs/PILOT.md` (the pilot itself).

## Install
1. `cp .env.example .env` and replace every placeholder. Keep `COMPOSE_PROFILES` empty.
2. Write the mapping file for the real system in `mappings/`. Leave out a table or field the system does
   not have: what depends on it is switched off or shown as unknown.
3. `docker compose up -d --build --wait db backend frontend`
4. Preflight (SELECT only): `docker compose run --rm backend python -m app.sync check`
   It must report `ok: true`: every mapped column exists and the login cannot write.
5. Measure the load on the source, at a quiet time first:
   `docker compose run --rm backend python -m app.sync benchmark`
6. First owner: `docker compose run --rm -it backend python -m app.auth create-owner NAME`
7. Admin > Data source: watch the first sync. Admin > Features: switch off what is not wanted.

## Switching features
Owner: Admin > Features. Installer (cannot be overridden by the owner): `FEATURES_DISABLED=telegram,ai_assistant`.

## When something is wrong
| Symptom | Where to look | What to do |
|---|---|---|
| "Sync is failing" | Admin > Data source, recent runs | Run the check; confirm the source PC is on |
| "refusing to remove N of M rows" | same | Check the source table is intact before anything else |
| Reconciliation mismatch | the run's differences | Compare that day with the source system's own report |
| "data from source X" | backend log | A companion database serves one source; use a new one |
