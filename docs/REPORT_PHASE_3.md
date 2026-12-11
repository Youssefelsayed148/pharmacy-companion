# Report: Phase 3 (dashboard)

All figures below come from the FAKE legacy database, never real data. Currency is not set, so amounts are plain numbers.

## What exists

**Backend additions** (migration `0005`, with downgrade): tables `kpi_snapshot`, `order_draft`, `report_run`. Endpoints for settings, sales overview, KPIs, stock list and item detail, search, the assistant's four fixed questions, report list and PDF, order approval with CSV export, and server-sent events. A daily PDF report (ReportLab) is scheduled at 21:00. Exact JSON is in `docs/API.md`.

**Frontend** (`frontend/`, 42 files, 2,107 lines of ts/tsx/css): Home, Expiry center, Orders, Stock, Daily report, assistant, item drawer (`?item=`), Ctrl+K command palette, light and dark themes (per browser), phone layout with a bottom tab bar, installable PWA, and an nginx `frontend` service in Compose. All text is in `src/strings/en/`; all colors come from `src/theme/theme.css`.

**Libraries:** Vite, React 19, TypeScript, React Router, TanStack Query, Tailwind v4, Radix (dialog, tabs), cmdk, Recharts.

## Results on the fake data

| Horizon | Batches | Value at risk | Likely unsold |
|---|---|---|---|
| Expired | 39 | 80,735.07 | 80,735.07 |
| 30 days | 39 | 98,031.53 | 90,064.94 |
| 60 days | 42 | 108,372.87 | 79,881.91 |
| 90 days | 38 | 99,471.02 | 55,224.84 |

Total expiring value 386,610.49; 18 shortages, estimated order value about 10,271.56 across 10 suppliers; dead stock 0 items. Sales today (including simulated sales) 11,309.52 from 22 invoices, +53% against the same weekday last week.

## How it was checked

- **Backend tests:** 11 pass on real PostgreSQL 16 (4 Phase 1, 4 Phase 2, 3 Phase 3: sales change vs last week, order approval CSV totals, daily report totals equal the source). A mutation check on the change-percentage formula made the sales test fail, as it should.
- **Endpoints:** all answered as documented, including 404 for an unknown item and 422 for bad input. The PDF starts with `%PDF`. SSE emitted `sync`, `alerts` and heartbeat events.
- **Build:** `npm run build` (type-check plus Vite) passes.
- **Accessibility:** axe-core (WCAG A, AA and best-practice rules) on 6 routes x light/dark x desktop/phone: clean after fixes, 0 JavaScript errors. Findings fixed on the way: a focusable chart inside `aria-hidden`, low contrast on inactive tab counts, heading order on Expiry, a missing h1 on the phone Assistant tab.
- **Behavior (19 checks pass):** Ctrl+K opens, search returns results, Esc closes; a palette item opens the drawer, Esc closes it; theme toggles and persists after reload; the sales KPI updated live after a simulated sale (+48% to +53%); editing an order quantity then approving downloaded a CSV with the edited quantity; the PDF link serves `application/pdf`; Stock tabs and search work; reduced motion shortens animations; the phone shows 4 bottom tabs with no horizontal scroll; the assistant answers a fixed question.
- **Failing sync:** with an unreachable legacy port, status became `failing`, the banner and top-bar pill showed it, and it returned to `ok` after recovery.
- **PWA (production build):** manifest, icons, active service worker, and the shell renders offline.
- **Conventions:** no hard-coded colors and no physical left/right CSS in `frontend/src`.

## NOT verified

- `docker compose up`: no Docker daemon here, so the Compose files, nginx frontend service and `reports` volume are untested.
- The 21:00 report job has never fired.
- SSE with several clients, and with more than one backend process.
- Dead-stock screens with data (the fake set has none).
- A pixel comparison with the prototype. It cannot be opened from this container; I matched its tokens and layout from source. Please review the look.

## Known limits

Payment split shows "not available yet". Non-sales sparklines are empty until snapshots accumulate (3 so far). No login or roles (`actor` is free text). No Arabic yet. No Excel export. The likely-unsold rate is per item and applies to every batch of that item. The expiry list shows up to 200 rows per tab. The sync banner shows raw error text including host and port. The build warns about a chunk over 500 kB. Telegram, closing and cash count, and credit and dues are not started.

## Questions for the owner

Lead time and cover days (placeholders 3 and 14), dead-stock window (placeholder 90), currency, daily target, owner name, pharmacy name, report hour.
