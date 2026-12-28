# STATE.md: progress record

Last updated: 2026-12-28 (Claude Code: v2 phases 0-5 and 7 built on local branch `v2-phase-7`; nothing pushed; stopped at the owner decisions and the real-world items below)

## v2 expansion (plan `docs/Pharmacy_Companion_Extended_Master_Implementation_Plan_v1.1.md`)
Its phase numbers are separate from the original phases below. Approved 2026-12-28: build phases 0-5 and 7 on
branches `v2-phase-N`; Phase 6 is skipped. Nothing is pushed or deployed without asking.

- [x] Phase 0, stabilize: see `docs/REPORT_V2_PHASE_0.md`. 52 tests and the Docker check pass on fake data.
  Real ERP connection: **blocked** (needs permission, engine, read-only login).
- [x] Phase 1, foundation: see `docs/REPORT_V2_PHASE_1.md`. 60 tests pass. Real data comparison and ERP adapter:
  **blocked**. Source load: **built, not validated**.
- [x] Phase 2, inventory: see `docs/REPORT_V2_PHASE_2.md`. 70 tests pass. Forecast quality: **built, not validated**.
  SPEC section 7 wording is proposed in the report and waits for approval.
- [x] Phase 3, procurement: see `docs/REPORT_V2_PHASE_3.md`. 80 tests pass. Time saved: **blocked** (needs staff).
- [x] Phase 4, finance: see `docs/REPORT_V2_PHASE_4.md`. 106 tests pass. All 18 findings of an independent review of
  phases 1-4 are fixed. `.env` now needs `PHARMACY_TZ`. Comparison with native reports: **blocked** (needs a pharmacy).
- [x] Phase 5, assistant and automation: see `docs/REPORT_V2_PHASE_5.md`. 163 tests pass, against local fakes only.
  Real model answers, the 28 evaluation questions and real Telegram delivery: **built, not validated** (needs keys, a
  budget, the pharmacist's agreement and the owner's approval).
- [x] Phase 7, hardening: see `docs/REPORT_V2_PHASE_7.md`. Version `2.0.0-rc.1`. 188 tests pass; all v2 screens checked in a
  browser. Pilot and owner acceptance: **blocked** (needs a pharmacy). Arabic wording: **blocked** (native speaker).

v2 next: approve the proposed SPEC wording (reports 2 and 3), agree the placeholder values, add `PHARMACY_TZ` to `.env`,
then decide on pushing. `v2-phase-7` contains all earlier v2 branches.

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
- Checked on throwaway PostgreSQL 16 clusters: 4 tests pass; live run picked up simulated sales within seconds. NOT run: `docker compose up` (no Docker daemon in the build container), so the Compose files were untested at that point (since run: see "Local Docker run" below).
- [x] Phase 2, alerts (migration 0004: `alert`, `alert_action`, `settings`): expiry with value at risk, expired/30/60/90 windows and "likely unsold"; shortages with suggested reorder quantities and estimated cost; dead stock; alert engine (idempotent, keeps staff actions); API `/alerts`, `/alerts/summary`, `/alerts/{id}/actions`, `/orders/suggestions`, `/orders/export.csv`; scheduler runs rules after changed syncs, hourly and nightly. 8 tests pass, checked on throwaway PostgreSQL 16 (Docker still not run). On the fake data: 158 expiry alerts, 18 shortages, 0 dead-stock items.
- [x] Report for Phases 1 and 2: `docs/REPORT_PHASE_1_2.md`
- [x] Phase 3 (steps 7 to 10), dashboard: backend additions (migration 0005: `kpi_snapshot`, `order_draft`, `report_run`; endpoints for settings, sales, KPIs, stock, search, assistant, reports, SSE events, order approval; daily PDF with ReportLab, job at 21:00; documented in `docs/API.md`); frontend (Vite, React, TypeScript, Tailwind v4 on the theme variables, Radix plus cmdk, Recharts): Home, Expiry, Orders, Stock, Daily report, assistant, item drawer, Ctrl+K palette, light/dark, phone layout, PWA, nginx `frontend` service in Compose. 11 backend tests pass. Axe-core clean on 6 routes x light/dark x desktop/phone; 19 browser behavior checks pass. Report: `docs/REPORT_PHASE_3.md`.
- [x] Phase 4, money screens (migrations 0006 and 0007, with downgrades): shift closing with a blind cash count, customer credit with ageing (payments applied to the oldest charges first), supplier dues (payments to the earliest-due invoice first; invoices can come from a synced purchase). Screens Closing, Credit, Supplier dues, two Home insight cards, nav entries (phone: "More screens" on Home). 19 backend tests pass (8 new in `tests/test_finance.py`); axe-core clean on 38 states; 36 browser checks pass. Report: `docs/REPORT_PHASE_4.md`.
- [x] Phase 5 (approved scope: Telegram and free-text questions; invoice reading deliberately NOT built): Telegram daily summary and PDF (scheduler, manual endpoint, button on the Report screen, `notification_log`); free-text assistant in Arabic and English through the official Anthropic SDK with seven fixed read-only tools, off by default (`AI_ENABLED`), every question in `assistant_run`; Arabic UI with right-to-left layout and a language switch (migration 0008). 27 backend tests pass (8 new, using local fake Telegram and model servers); axe-core clean on 80 states; behavior checks pass against the fakes. Report: `docs/REPORT_PHASE_5.md`.
- [x] Phase 6, pilot readiness (migration 0009): login with argon2 passwords and server-side sessions (lockout after 5 failures), roles cashier/pharmacist/owner enforced on every route, actor taken from the login, append-only activity log, Admin screen (Users, Activity, Backups, Settings), nightly `pg_dump` backups with retention, failure banner and a restore tool, Excel export for orders, `docs/PILOT.md`, `scripts/verify_compose.sh`. 42 backend tests pass (15 new in `tests/test_security.py`, real pg_dump/pg_restore); axe-core clean on 160 states; 38 browser checks pass. Report: `docs/REPORT_PHASE_6.md`.
- [x] Phase 7, safer backups and assistant caps (migration 0010): optional `age`-encrypted backups (public key on the PC, private key offline), optional second backup copy with a warning state, cashier no longer sees order totals in assistant answers, per-person daily question and token caps (owner-editable). 50 backend tests pass (8 new in `tests/test_phase7.py`), 8 mutation checks caught, browser check in English and Arabic. Report: `docs/REPORT_PHASE_7.md`.

- [x] Local Docker run (2026-12-17): `verify_compose.sh` found two blockers. (1) `.gitignore` line `reports/` also matched `backend/app/reports/`, so `daily.py` was never committed and the backend could not start. Replaced by `/reports/`; `backend/app/reports/daily.py` is now a STAND-IN rewritten from `docs/API.md` and the callers (same function names and JSON, new PDF layout), not the original. Its own pytest test was not run. (2) host port 5432 was taken: compose now uses `${DB_HOST_PORT:-5432}`. One-command start: backend healthcheck, `bootstrap` service in profile `dev` (`scripts/bootstrap.py`), frontend waits for it (`required: false`). Checked on a clean throwaway project (19 s) and on a re-run (all steps skipped). `verify_compose.sh` was rewritten (non-interactive, uses the bootstrap) and passes end to end: start, 401 without login, nginx `/api` proxy, backup, and restore into a throwaway database (300 items back). It found a third problem: the image's `pg_dump` 17 writes `SET transaction_timeout`, which the postgres:16 server rejects, so every restore failed. `backup.py` now ignores that one known error and still fails on any other (the repo's pytest for backups was not re-run).

## In progress
- [ ] Nothing. Original phases 1 to 7 and v2 phases 0-5 and 7 are built; waiting for the decisions under "v2 next"

## Next
1. Youssef reviews the UI against the prototype (not comparable pixel by pixel from the build container)
1b. Decide with the owner: the expected cash depends on the cashier typing the card/non-cash total (legacy has no payment type yet); the role split; how long to keep backups and data
2. Done on a development PC (see "Local Docker run"). Still to do: run `scripts/verify_compose.sh` once on the pharmacy PC, and re-run the backend pytest suite after the `daily.py` stand-in and the `backup.py` change
3. Test the discovery script on a normal PC before the visit
4. Owner inputs: lead time and cover days (placeholders `[3]` and `[14]`), dead-stock window (90), currency, daily target, owner and pharmacy names
5. Later, not started: invoice reading from photos with staff approval (needs the owner's written agreement), per-address login limits, a data-retention job (activity log, sessions, sync runs), payment type from sync (waits on the real database), cloud backup upload
5b. Phase 7 owner choices: where the second copy goes, who keeps the age private key (test one restore with it), the assistant caps (placeholders 30 questions, 200000 tokens)
6. Review the Arabic text with a native speaker; try Telegram and the assistant once with a real bot token and API key (never reached from the build container)

## Blocked or waiting on the pharmacy visit
- Database engine, version and name
- Written permission from the owner, and the vendor's license terms
- A read-only login
- Whether cost and batch expiry are recorded reliably
- Price, duration and pilot success numbers (set with the owner after the audit)

## Known limits (Phase 3)
- Docker, Compose and nginx now run (2026-12-17); the `reports` volume was not checked after a 21:00 job.
- The daily-report job (21:00) is registered but has never fired; PDF generation was run by hand and by test.
- SSE assumes one backend process; tested with one client.
- The fake data has 0 dead-stock items, so dead-stock screens were not seen with data.
- Payment split on the report shows "not available yet" (not in the legacy model).
- Non-sales KPI sparklines are empty until `kpi_snapshot` rows accumulate.
- Theme is stored per browser.
- Expiry batch list shows up to 200 rows per tab. The sync banner shows raw error text.
- The build warns about a chunk over 500 kB.

## Known limits (Phase 4)
- Shift times need `PHARMACY_TZ` to be the pharmacy's zone; the connection check compares both clocks.
- Non-cash total is typed by the cashier at close; once the real legacy payment data is known it can be read from sync.
- Voids are owner-only and keep the row.
- The 91+ day ageing bucket is covered by a unit-level check only, not in the browser. A backend restart in the middle of a shift was not tested.
- Phone navigation: four bottom tabs, other screens through "More screens" on Home and the palette; the whole phone flow was not tested end to end.

## Known limits (Phase 5)
- Telegram and the model service were only tested against local fakes: no real delivery and no real model answer was seen.
- The assistant sends the pharmacy's figures (item names, totals, supplier dues) to the model service when switched on. Customer names are never sent. Keep it off until the owner agrees.
- Switching language remounts the screens, so an open chat is cleared. Arabic text is an unreviewed draft. The palette and the phone "More screens" list were not checked in Arabic.
- No per-user limit or cost cap on assistant questions; tokens are logged in `assistant_run`.

## Known limits (Phase 6)
- Docker, Compose, nginx and the backup tool inside the container now run (2026-12-17): backup and restore pass. The pg_dump 17 client against the postgres:16 server needs the `transaction_timeout` workaround in `backup.py`; a matching 16 client would be cleaner.
- Backups stay on the same PC unless copied by hand; no off-site copy, no encryption of the dump files (mode 600 only; disk encryption is the plan, see PILOT.md).
- Sessions last 12 hours (`SESSION_HOURS`) and there is no password-reset email: the owner resets passwords. The login lockout is per username, not per address.
- CSRF protection relies on SameSite=Lax cookies and JSON bodies; there is no separate token.
- Roles are fixed (three), not editable. The cashier can see the fixed-question assistant answers, including order totals.
- Arabic wording for the new screens is a first draft. On phone the Users table scrolls sideways.

## Known limits (Phase 7)
- The image with `age` was not used for an encrypted backup in Docker, a real USB drive or share, and a real model call were not tried. The token cap is checked before a question, so one long answer can pass it once. Encrypted backups cannot be opened without the private key file.
- axe-core was not re-run for the new Settings fields and banner text.

## Notes for the next session
- Done on a development PC: `docker compose up -d --build --wait` with `COMPOSE_PROFILES=dev` starts everything. Next: run the backend tests, and ask for the original `daily.py` (the current one is a stand-in).
- Known limits: rows committed late with an older modified date are missed by the fast poll and caught by the nightly reconciliation. Only sale and purchase lines are re-checked by date; the likely-unsold rate is per item and applies to every batch of that item (as SPEC writes it); the "failure alert" in Phase 1 is the `sync_run` record plus `/sync/status` (the `alert` table and dashboard banner come later).
- When the real database is known, only the adapter and the mapping file should need to change.
