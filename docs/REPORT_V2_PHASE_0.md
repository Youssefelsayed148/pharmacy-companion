# v2 Phase 0: stabilize (branch `v2-phase-0`)

All evidence below is on FAKE data on a development PC. It says nothing about production readiness.

## What changed
- `scripts/test.sh`: the backend tests run in Linux containers with throwaway databases.
- Backup tools now match the server (PostgreSQL 16). The ignored restore error is gone: any restore error fails.
- The Expired tab no longer suggests discounting or moving expired stock forward.
- Two edge-case tests (late row with an old modified date; shortage with no known cost).
- `docs/CONNECTOR_CHECKLIST.md` and a new read-only `scripts/discovery.ps1` (the earlier script was never in the repo).

## Demo
`bash scripts/test.sh`, then `bash scripts/verify_compose.sh`.

## Evidence (2026-12-28)
- Baseline before changes: 50 tests passed, frontend build passed.
- After changes: 52 tests passed.
- `verify_compose.sh` in a separate project with its own ports passed: start, fake data, login required, owner
  login, daily report PDF, nginx proxy, backup, restore into an empty database (300 items).
- `discovery.ps1` ran on the development PC (not a pharmacy PC).

## Gate
| Item | Result |
|---|---|
| Targeted regression and end-to-end tests green | Passed (fake data) |
| Known limitations documented | Below |
| Real ERP connection authorized or marked blocked | **Blocked**: needs owner contact, permission, engine, read-only login |

## Known limits
- The daily report module is still the stand-in.
- Dumps made earlier with the version 17 client may not restore with version 16 tools. Only development
  dumps exist, so none are needed; take a new backup after updating.
- Batches, items and stock rows deleted in the source are not removed yet (Phase 1).
- A source without batch cost cannot be synced yet (Phase 1).
