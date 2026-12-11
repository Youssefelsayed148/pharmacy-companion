# Report: Phase 1 and Phase 2

Date: 2026-12-11. Branch `claude/pharmacy-companion-skeleton-iqozkd`, draft PR #1.

All figures below come from the **generated fake database**. They are not real pharmacy figures and say nothing about a real pharmacy. Currency is not set yet, so amounts are plain numbers `[currency]`.

## 1. Summary
- **Phase 1 (core sync) is built.** The companion copies a read-only legacy database into its own PostgreSQL, keeps it fresh by polling, logs every run, and re-checks the last 7 days every night.
- **Phase 2 (alerts) is built.** Expiry alerts with value at risk and "will it sell in time", shortages with suggested reorder quantities grouped by supplier, and dead stock. They are served by a small API and can be marked done, postponed or assigned.
- **Not built:** the dashboard (Phase 3), the PDF, live push to screens, Excel export, roles and login.
- **Not verified:** `docker compose up`. The build container has no Docker daemon, so everything was verified on throwaway local PostgreSQL 16 clusters. The Compose files are untested.
- **Nothing runs against a real pharmacy yet.** The real database engine, login and mapping come from the pharmacy visit.

## 2. Phase 1: what exists
| Part | What it does |
|---|---|
| Fake legacy database (`fake_legacy/`) | Messy legacy names (`tbl_Items`, `Exp_Dt`), seeded and repeatable. Can plant an edit, a delete and a return, and simulate new sales. The generator refuses any database not named `fake_legacy*`. No customer or patient data. |
| Read-only login | Role `legacy_ro` has SELECT only and a read-only default. The adapter also opens read-only sessions with a statement timeout. |
| Mapping (`mappings/fake_legacy.yaml`) | One YAML file maps legacy names to the standard model. The loader names every missing or unknown field, and records a hash of each loaded version. |
| Adapter and delta sync | Pulls only rows changed since the last cursor, in small batches, and upserts by source id. Running it twice changes nothing. |
| Scheduler | Polls every 15 s in opening hours (07:00 to 23:00) and every 5 min at night, with backoff after errors. All values are settings. |
| Nightly reconciliation | Re-pulls the last 7 days of sales and purchases, removes rows deleted in the source, and compares the daily sales totals with the source. A mismatch fails the run. |
| Run log and status | Every run is a `sync_run` row. `GET /sync/status` returns `ok`, `late`, `failing` or `never`. |

Companion tables: `supplier`, `item`, `batch`, `stock_level`, `sale_line`, `purchase_line`, `sync_run`, `sync_cursor`, `mapping_version`. Migrations 0001 to 0003, each with a downgrade.

## 3. Phase 2: what exists
| Rule | Definition used |
|---|---|
| Value at risk | quantity x unit cost per batch with stock. Alerts rank by it. |
| Expiry windows | Already expired (0), then 30, 60, 90 days. Each batch is in its tightest window, and the 30/60/90 limits are inclusive. |
| Will it sell in time | `max(0, ceil(quantity - daily rate x days left))`. Rate = net units sold in the 30 full days before today / 30, per item. 0 likely unsold shows as "sells in time". |
| Shortage | Stock below the item's minimum. Suggested = `max(0, ceil(rate x (lead + cover)) - stock, minimum - stock)`. Each suggestion carries the stock, minimum, sales, rate, lead time and cover days behind it, plus an estimated cost from the latest purchase. |
| Dead stock | Stock on hand and no sale in the window (default 90 days). Items first bought inside the window are skipped. Money tied up = quantity x cost. |

Alerts live in `alert` and staff actions in `alert_action` (done, postponed, assigned). A handled alert stays handled while true, resolves when the condition clears, and reopens if it returns. Settings live in `settings` (migration 0004, with downgrade).

API: `GET /alerts` (ranked, filters), `GET /alerts/summary` (KPI numbers), `POST /alerts/{id}/actions`, `GET /orders/suggestions` (grouped by supplier), `GET /orders/export.csv`. Rules run after any sync that changed rows (shortage), hourly (expiry, dead stock), and after the nightly reconciliation.

## 4. Results on the fake data
Generated at default size (seed 42, 120 days), then synced and run through the rules.

| Item | Result |
|---|---|
| Rows copied | 10 suppliers, 300 items, 596 batches, 300 stock levels, 5,275 sale lines, 596 purchase lines |
| Expiry alerts | 158 open: 39 expired (value 80,735.07), 39 in 30 days (98,031.53), 42 in 60 days (108,372.87), 38 in 90 days (99,471.02) |
| Verdicts | 143 "likely unsold", 15 "sells in time" |
| Likely-unsold value | 305,906.76 across expiring batches (expired: 80,735.07; 30 days: 90,064.94; 60: 79,881.91; 90: 55,224.84) |
| Shortages | 18 items below minimum, estimated order value 10,271.56 |
| Dead stock | 0 items. The fake sales are spread across all items, so none went 90 days unsold. This is a property of the fake data, not proof the rule works on real data. The rule is covered by a hand-checked test. |

One alert checked by hand: batch B67366 has 79 units, 12 sold in 30 days (0.4 per day) and 54 days left, so likely unsold = ceil(79 - 21.6) = 58. The alert says 58, with value 79 x 100.58 = 7,945.82.

## 5. How it was verified
- **8 automated tests pass** on real databases with no mocks:
  - reconciliation: synced sales total equals the source total for every day in the window, after a planted edit, delete and return
  - sync idempotence, the read-only login, and a failed sync being logged and shown as `failing`
  - expiry windows, value at risk and likely unsold; reorder quantity and the minimum floor; the dead-stock cutoff; alert idempotence and staff actions
- **The tests can fail.** Temporarily breaking the rounding or a window boundary made the expiry and reorder tests fail.
- **Live run:** the scheduler picked up simulated sales within seconds, then recomputed shortages. `/health` and the API endpoints answered with no errors in the server log.
- Migrations 0001 to 0004 upgrade and downgrade cleanly.

## 6. Limits and risks
- Docker Compose is untested (see above).
- A row committed late with an older modified date is missed by the fast poll. The nightly check catches it, but only for sales and purchase lines.
- The likely-unsold rate is per item and applies in full to every batch of that item (as SPEC writes it), which understates unsold stock for items with several batches.
- Dead stock and expiry can count the same expired batch twice (once in each money total).
- "Failure alerts" for sync are the `sync_run` record and `/sync/status` only. There is no banner, notification or Telegram yet.
- No login or roles: actions record a free-text `actor`.
- The adapter supports PostgreSQL only. Other engines (SQL Server, MySQL, Firebird) need new adapters.
- Timestamps from the legacy system are treated as pharmacy local time with no time zone.

## 7. Open questions for the owner
- Real lead time per supplier, and cover days. The defaults (`[3]` and `[14]` days) are placeholders.
- Dead-stock window (default 90 days) and whether expired stock should be reported separately.
- Currency and the daily sales target (settings are not wired to the screens yet).
- Whether the legacy system records cost and batch expiry reliably. All Phase 2 value figures depend on that.

## 8. Next
Phase 3, screens: frontend foundation, shared components, Home, Expiry, Orders, Stock, daily PDF, phone layout and PWA. Then the pharmacy audit.
