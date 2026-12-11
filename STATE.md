# STATE.md: progress record

Last updated: 2026-12-11 (end of Phase 2 session)

## Decisions agreed
- Build a read-only companion beside the existing system. Do not replace it and do not modify its program.
- Live database reading with fast polling every 15 to 30 seconds. A change feed is a later upgrade, only if needed.
- Version 1 is phases 0 to 3. Money features come after the pilot.
- English screens first, with all text in one place so Arabic can be added later.
- One repo with `backend/` and `frontend/`. Mapping file in YAML.
- Stack: Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, APScheduler, React.
- Value at risk is quantity x purchase cost per batch, and alerts are ranked by it.
- No WhatsApp. Telegram later, if requested.
- UI direction approved: the modern prototype (insight feed, KPI cards with sparklines, charts, assistant panel, detail drawer, command palette, light and dark themes, phone view). It is the visual reference in `docs/SPEC.md` section 8.
- Expiry alerts add a "will it sell in time" verdict and a "likely unsold" value, next to expiring value.
- Version 1 assistant panel answers four fixed questions from queries, with no language model.
- Phone access is a PWA over a private network (Tailscale) or a Cloudflare Tunnel. No separate native app.

## Done
- [x] Scope, approach and phases agreed
- [x] Arabic one-page proposal for the owner (price and duration are placeholders)
- [x] Discovery PowerShell script written (untested on Windows)
- [x] SPEC.md, AGENTS.md, STATE.md drafted
- [x] Clickable UI prototype approved by Youssef (desktop with light and dark, plus phone view): https://claude.ai/artifact/3GH5z8Qz3y9KyichV8BXMx
- [x] UI and UX section added to the spec, with the "will it sell in time" rule
- [x] Docs copied into the repo and committed
- [x] Step 1, repo skeleton: folders per AGENTS.md, Docker Compose (companion PostgreSQL + backend), `.env.example`, `.gitignore`, FastAPI `/health`, Alembic with an empty first migration, README. Checked: `/health` returns 200, Alembic upgrade and downgrade run on PostgreSQL 16. `docker compose up` itself was not run (no Docker daemon in the build container), so run it once on a machine with Docker.
- [x] Step 2, fake legacy database: `fake_legacy/` (messy quoted names, 300 items, 596 batches, 120 days of sales at default size), read-only role `legacy_ro`, generator guarded to `fake_legacy*` databases, late-changes and simulate commands, Compose `legacy_db` and `fake_legacy_tools`
- [x] Step 3, mapping format and loader: `mappings/fake_legacy.yaml`, validation that names every missing or unknown field, `mapping_version` table (migration 0002)
- [x] Step 4, read-only adapter, delta sync (idempotent, small batches, cursor per table), `sync_run` log, APScheduler (fast in opening hours, slow at night, backoff), `GET /sync/status` (migration 0003; added `sync_cursor` table, not in the original spec list)
- [x] Step 5, nightly 7-day reconciliation (re-pull, remove vanished rows, compare daily sales totals, mismatch fails the run) and 4 tests (reconciliation total, idempotence, read-only login, failed sync visible)
- Checked on throwaway PostgreSQL 16 clusters: 4 tests pass; live run picked up simulated sales within seconds. NOT run: `docker compose up` (no Docker daemon in the build container), so the Compose files for `legacy_db`, `fake_legacy_tools` and the backend wiring are untested.
- [x] Phase 2, alerts (migration 0004: `alert`, `alert_action`, `settings`): expiry with value at risk, expired/30/60/90 windows and "likely unsold"; shortages with suggested reorder quantities and estimated cost; dead stock; alert engine (idempotent, keeps staff actions); API `/alerts`, `/alerts/summary`, `/alerts/{id}/actions`, `/orders/suggestions`, `/orders/export.csv`; scheduler runs rules after changed syncs, hourly and nightly. 8 tests pass, checked on throwaway PostgreSQL 16 (Docker still not run). On the fake data: 158 expiry alerts, 18 shortages, 0 dead-stock items.
- [x] Report for Phases 1 and 2: `docs/REPORT_PHASE_1_2.md`

## In progress
- [ ] Nothing. Phases 1 and 2 are built; waiting for review of PR #1 and a plan for Phase 3 (screens)

## Next
1. Frontend foundation: theme variables, strings file, layout shell with navigation, top bar and theme toggle (confirm component and chart libraries first, SPEC 12)
2. Shared components: KPI card, insight card, tabs, status chip, drawer, command palette, stepper, charts
3. Home screen with live updates, then Expiry, Orders, Stock, then the daily PDF
4. Phone layout and PWA manifest
5. Test the discovery script on a normal PC before the visit
6. Owner inputs for the rules: lead time and cover days (placeholders `[3]` and `[14]`), dead-stock window, currency, daily target

## Blocked or waiting on the pharmacy visit
- Database engine, version and name
- Written permission from the owner, and the vendor's license terms
- A read-only login
- Whether cost and batch expiry are recorded reliably
- Price, duration and pilot success numbers (set with the owner after the audit)

## Notes for the next session
- Run `docker compose up --build` once on a machine with Docker and confirm the stack (`legacy_db`, backend, `fake_legacy_tools`).
- Known limits: rows committed late with an older modified date are missed by the fast poll and caught by the nightly reconciliation. Only sale and purchase lines are re-checked by date; the likely-unsold rate is per item and applies to every batch of that item (as SPEC writes it); the "failure alert" in Phase 1 is the `sync_run` record plus `/sync/status` (the `alert` table and dashboard banner come later).
- When the real database is known, only the adapter and the mapping file should need to change.
