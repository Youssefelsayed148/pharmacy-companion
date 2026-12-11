# STATE.md: progress record

Last updated: 2026-12-11 (end of step 1 session)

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

## In progress
- [ ] Step 2, fake legacy database: waiting for its own plan and approval

## Next
1. Generate the fake legacy database (messy names, batches with expiry, sales, purchases, suppliers)
2. Mapping file format and loader with validation
3. Read-only adapter for the fake database, then the delta sync and the `sync_run` log
4. Reconciliation test: synced sales total equals the source total
5. Expiry rules with value at risk, then shortages, then dead stock
6. Frontend foundation: theme variables, strings file, layout shell with navigation, top bar and theme toggle
7. Shared components: KPI card, insight card, tabs, status chip, drawer, command palette, stepper, charts
8. Home screen with live updates, then Expiry, Orders, Stock, then the daily PDF
9. Phone layout and PWA manifest
10. Test the discovery script on a normal PC before the visit

## Blocked or waiting on the pharmacy visit
- Database engine, version and name
- Written permission from the owner, and the vendor's license terms
- A read-only login
- Whether cost and batch expiry are recorded reliably
- Price, duration and pilot success numbers (set with the owner after the audit)

## Notes for the next session
Start from "Next" step 1 (fake legacy database), after a plan is approved. Run `docker compose up --build` once on a machine with Docker to confirm the stack. When the real database is known, only the adapter and the mapping file should need to change.
