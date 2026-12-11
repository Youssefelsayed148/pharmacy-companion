# Pharmacy Companion: Specification

## 1. What we are building
A **read-only companion** that runs beside a pharmacy's existing Windows system. It reads the live database of that system, copies what it needs into its own database, and shows what needs action today. The pharmacy keeps selling in its current program. If the companion stops, selling is not affected.

## 2. End goal (what the owner sees)
- **Morning:** one screen with items expiring soon and the money at risk, items below minimum with a draft order per supplier, and yesterday's sales.
- **During the day:** the screen updates within seconds of a sale. An item that reaches zero appears in the shortage list.
- **Evening:** a daily PDF report, and later a Telegram message.

## 3. Scope
### Version 1 (phases 0 to 3)
1. **Audit and connection proof:** identify the database, use a read-only login, match one day's sales total against the legacy system's own report.
2. **Core sync:** connector, mapping file, fast polling, nightly reconciliation, "last synced" indicator, failure alerts.
3. **Alerts:** expiry center (90/60/30 days, value at risk), shortages with suggested reorder quantities, dead stock.
4. **Screens:** Home (insight feed, KPI cards, charts, assistant panel), Expiry center, Orders, Stock, Daily report with PDF, live updates, light and dark themes, and a phone layout for the owner. Details in section 8.

### Later versions
- Phase 4: shift closing (blind cash count), customer credit, supplier dues.
- Phase 5, only if requested: Telegram reports, invoice reading from photos with staff approval, plain-language questions in Arabic and English.

### Non-goals
- No writing to the legacy database, ever, in version 1.
- No changes to the legacy program, no decompiling, no license bypassing.
- No WhatsApp (Meta restricts drug sales and promotion).
- No medical or dosing advice. That stays with the pharmacist.
- No multi-branch support in version 1.

## 4. Architecture
`Legacy DB -> connector (read-only) -> staging -> standard model -> rules engine -> API -> dashboard / PDF`

- **Connector layer:** one adapter per database engine (SQL Server, MySQL, PostgreSQL, Firebird, others later). Only the adapter and the mapping file change for a different system.
- **Mapping file (YAML):** maps legacy table and column names to the standard model. Editable on site without code changes.
- **Rules engine:** one function per feature (expiry, shortage, dead stock), working incrementally on changed items.
- **Companion database:** PostgreSQL. Holds the standard model plus the companion's own records.
- **API:** FastAPI. Live updates to the dashboard by server-sent events or WebSocket.
- **Dashboard:** React, English first, all text in one place so Arabic labels can be added without a rewrite.

## 5. Sync design
- **Fast polling:** every 15 to 30 seconds, check the newest ID or modified date per table. If it changed, pull only the new or changed rows.
- **Adaptive schedule:** fast during opening hours, slow at night. Expiry, dead stock and reports run hourly or daily, not on every poll.
- **Nightly reconciliation:** recheck the last 7 days to catch edits, returns and deleted invoices.
- **Safety:** read-only login, query timeouts, small batches, one connection, backoff on errors.
- **Visibility:** a `sync_run` record per run. The dashboard shows "last synced" and a clear warning when the sync is late or failing.
- **Possible later upgrade:** a database change feed (CDC, binlog, logical replication) only if measured delay hurts, and only with a backup and owner or vendor approval. No triggers in the legacy database.

## 6. Data model
### Standard tables (copied from the legacy system)
`item`, `batch` (expiry, quantity, cost), `stock_level`, `sale_line`, `purchase_line`, `supplier`

### Companion's own tables
`alert`, `alert_action` (done, postponed, assigned), `sync_run`, `report_run`, `settings`, `mapping_version`

## 7. Rules (version 1)
- **Value at risk:** for each batch, quantity x purchase cost. Cost, not selling price. Potential sales value may be shown as a second number. Alerts are ranked by value at risk.
- **Expiry alerts:** batches expiring within 90, 60 and 30 days. Suggested action (return to supplier, discount, move forward), decided by staff.
- **Will it sell in time:** for each batch, units likely unsold at expiry = max(0, ceil(batch quantity - daily sales rate x days left)), where the daily rate is the last 30 days of sales divided by 30. A batch with 0 likely unsold is shown as "Sells in time". "Likely unsold value" (units x cost) is shown beside the expiring value, and insight cards lead with it. Expiring value stays defined as quantity x purchase cost.
- **Shortage:** item below its minimum level. Suggested quantity from recent sales and lead time, editable, grouped by supplier, exportable to Excel or CSV. Each suggestion can show the sales and stock behind it.
- **Dead stock:** no sales within a configurable window (default 90 days), with the money tied up.
- **Instant events:** the last unit sold, negative stock, a failed or late sync.

## 8. UI and UX
The visual reference is the clickable prototype (sample data): https://claude.ai/artifact/3GH5z8Qz3y9KyichV8BXMx. Build the real screens to match its look, layout and behavior.

### Principles
- **Action first:** every alert says what is wrong, why, and what to do, with one-tap actions (open, snooze, mark done). No dead-end numbers.
- **Explain suggestions:** reorder quantities and expiry verdicts show the sales and stock behind them.
- **Calm and modern:** soft cards, clear hierarchy, red or amber only for what is urgent.
- **Live:** new data animates in (bars, rings, feed items) and the screen always shows "last synced".

### Layout
Left navigation with badges. Top bar with the command-palette search, sync status, theme toggle and user. Detail drawer slides in from the side for any item or batch.

### Screens in version 1
| Screen | Contents |
|---|---|
| Home | KPI cards with sparklines (sales today with change vs last week's same day, expiring value, items below minimum, dead stock), ranked insight feed, 14-day sales chart, expiring value by horizon, daily target ring, assistant panel |
| Expiry center | Tabs for 30, 60 and 90 days, batch list with days left, value, and "will it sell in time" verdict |
| Orders | One card per supplier, editable quantities, line totals, approve and export |
| Stock | Tabs (All, Low or out, Expiring, Dead stock), health status, stock bar, sales, value |
| Daily report | Summary, payment split, attention items, download PDF |
| Item drawer | Stock, minimum, margin, 14-day sales, batches with verdicts, add to order, mark handled, snooze |

Later: Closing and cash count, Customer credit and supplier dues (phase 4).

### Components
KPI card with sparkline, insight card, segmented tabs, list row with status chip, detail drawer, command palette (Ctrl+K), quantity stepper, bar chart, progress ring, assistant chat panel, toast or inline confirmation.

### Theming
Light and dark themes through CSS variables (background, surface, line, text, muted, brand, danger, warn, ok, shadow). Text contrast at least 4.5 to 1 in both themes. The chosen theme is remembered per user.

### Motion and accessibility
- Animate live changes and drawer or palette transitions. Respect the reduced-motion setting.
- Real buttons, links and labeled inputs. Keyboard support: Ctrl+K opens search, Esc closes the drawer or palette, visible focus rings.
- Color is never the only signal: chips always carry text.

### Responsive and phone
- Desktop first, fluid layout that stacks on small screens.
- Phone view for the owner: Home, Expiry, Orders and Assistant behind a bottom tab bar. Installable as a PWA (web app added to the home screen).
- Remote access is through a private network (Tailscale) or a Cloudflare Tunnel, never by opening router ports. The PC must be on. Only summary data is shown on the phone.

### Language
English first. All UI text lives in one strings file, and layout uses logical CSS properties so Arabic and right-to-left can be added later without a rewrite.

### Assistant panel
Version 1 answers a fixed set of questions (what expires soon, what to order, sales today, dead stock) from database queries, with no language model. Free-text questions in Arabic and English come with the AI phase.

## 9. Security and privacy
- Read-only database login, ideally limited to the needed tables.
- Patient and customer details are excluded unless truly needed.
- Secrets stay in environment files, never in code or the repo.
- Roles: owner, pharmacist, cashier. Activity log for exports and approvals.
- Written permission from the owner is required before connecting. Check the vendor's license terms.
- The companion's database and backups are encrypted or access-controlled. Agree in writing how long data is kept.

## 10. Deployment
Docker Compose on the pharmacy's server PC or a small mini-PC on the same network, with a Windows service as the fallback. The dashboard is a web app served from that PC to browsers on the pharmacy network, and to the owner's phone through the private access described in section 8. Core features need no internet. Backups of the companion's own database run on a schedule with a failure alert.

## 11. Definition of done for version 1
- Synced sales totals match the legacy system's report for each test day.
- Expiry and shortage alerts match a hand check on seeded data and a shelf check at the pharmacy.
- The "likely unsold" figures match a hand calculation on seeded data.
- The built screens match the prototype in layout, light and dark themes, and the phone view.
- A failed or late sync is visible on screen.
- Tests cover the money logic and the reconciliation check only.
- The owner uses the Today screen daily for one week.
- `STATE.md` is current.

## 12. Open items
- Database engine, version and name (found during the audit).
- Frontend component and chart libraries. Proposal: Tailwind with shadcn/ui and Recharts, to be confirmed when the frontend starts.
- Remote phone access method: Tailscale or Cloudflare Tunnel, decided with the owner.
- Daily sales target source (owner-set value in settings) and the currency setting.
- Whether the legacy system records cost and batch expiry reliably.
- Final price, duration and pilot success numbers, set with the owner after the audit.
