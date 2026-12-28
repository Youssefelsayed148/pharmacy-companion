# v2 Phase 1: foundation and connectivity (branch `v2-phase-1`)

Tested on FAKE data only.

## What changed
- Connector interface (`app/adapters/base.py`); PostgreSQL is the only connector.
- Mappings may omit tables and fields. Missing values are unknown, never zero.
- Synced rows, cursors and runs carry a source key (migration 0011, with a downgrade).
- Reconciliation also removes items, batches, stock and suppliers deleted in the source, and stops if most
  of a table vanishes.
- Feature switches with source and deployment gating, enforced in API, jobs, search, report and AI tools.
- Data source view, connection check (columns present, login cannot write), run history, load benchmark.
- `docs/RUNBOOK.md`.

## Demo
Admin > Features: switch off Orders; the menu entry, card, screen and `/orders/*` disappear.
Admin > Data source: "Check the connection".

## Evidence (2026-12-28)
60 backend tests pass (8 new in `tests/test_foundation.py`), including migration down to 0010 and up.
Frontend type-check and build pass.

## Gate
| Item | Result |
|---|---|
| No source writes | Passed on fake data: read-only transactions; the check fails for a login that can write |
| Missing capabilities blocked | Passed (test with a partial mapping) |
| Disabled modules inaccessible through all entry points | Passed (API, assistant tools; navigation in the build) |
| No adverse operational impact | **Built, not validated**: run `app.sync benchmark` against the real server |
| Signed-off data comparison | **Blocked**: needs a pharmacy, permission and a read-only login |
| First real ERP adapter | **Blocked**: engine unknown |

## Known limits
- One source per companion database. A second source is refused: alerts and joins are not scoped by source.
- Deletions are noticed at the nightly reconciliation, not by the fast poll.
- A table or field removed from a mapping after data was synced keeps the old values until re-pulled.
