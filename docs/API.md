# Backend API (Phase 3 additions and earlier endpoints)

Routes have **no `/api` prefix** (the frontend proxy adds and strips it). All money is a decimal **string** (`"7945.82"`). Dates are ISO (`2026-12-11`). "Today" is the server's local date. Currency is a separate setting; amounts carry no symbol.

## Settings
- `GET /settings` -> `{"currency":null|str,"daily_target":null|str,"owner_name":null|str,"pharmacy_name":null|str,"report_hour":21}`
- `PUT /settings` partial body, same keys. `null` clears a value. `report_hour` 0-23, `daily_target` a number >= 0 (else 422). `report_hour` takes effect at the next backend start.

## Sales and KPIs
- `GET /sales/overview` -> `{"today":{"date","total","lines","invoices"},"same_day_last_week":{"date","total"},"change_pct":number|null,"series":[{"date","total"}x14, oldest first, zero-filled, last = today],"daily_target":str|null,"target_pct":number|null,"currency":str|null}`. `total` = sum(quantity x unit price), returns reduce it. `change_pct` is null when last week's total is 0. Today is a partial day.
- `GET /kpi/history` -> `{"expiring_value":[{"date","value"}],"items_below_minimum":[...],"dead_stock_value":[...]}`. Up to 14 days from the daily snapshot the rules engine writes. Short or empty at first.

## Alerts and orders (Phase 2)
Every alert `payload` now has `item_name` (expiry alerts gained it next to `batch_no`; shortage and dead-stock alerts already had it).

- `GET /alerts?kind=&horizon=&status=open&limit=100`, `GET /alerts/summary`, `POST /alerts/{id}/actions` `{"action":"done"|"postponed"|"assigned","snoozed_until"?,"assignee"?,"note"?,"actor"?}`
- `GET /alerts/summary` returns `expiring_by_horizon` (keys 0, 30, 60, 90, each with `value_at_risk`, `batches`, `likely_unsold_value`), `expiring_likely_unsold_value` (all horizons), `items_below_minimum`, `dead_stock`.
- `GET /orders/suggestions`, `GET /orders/export.csv`
- **New** `POST /orders/approve` body `{"supplier_source_id":str|null,"lines":[{"item_source_id","item_name","qty":int>=0,"est_unit_cost":str|null}],"actor":str|null}` -> `text/csv` attachment with header row `supplier,item,qty,est_unit_cost,est_line_total`, response header `X-Order-Draft-Id`. Lines with qty 0 are skipped (all zero -> 422, negative qty -> 422). Stored in `order_draft` as `approved` with the total of the lines that have a cost. Nothing is sent to the supplier.

## Stock
- `GET /stock?tab=all|low|expiring|dead&q=&limit=50&offset=0` -> `{"total":n,"items":[{"item_source_id","name","supplier_name":str|null,"stock":int,"min_qty":int,"health":"out"|"low"|"ok","units_30d":int,"value":str,"has_expiry_alert":bool,"is_dead":bool}]}`. `out`: stock <= 0; `low`: stock < min_qty. `value` = sum(quantity x unit cost) of batches with stock. `low` tab: out first, then by name. Other tabs: by value, largest first. `expiring`: has an open or handled expiry alert. `dead`: has an open dead-stock alert.
- `GET /items/{item_source_id}` (404 if unknown) -> `{"item_source_id","name","supplier_name","sell_price","avg_cost":str|null,"margin_pct":number|null,"stock","min_qty","units_30d","daily_rate":str,"sales_14d":[{"date","units"}x14],"batches":[{"batch_source_id","batch_no","expiry_date","days_left","quantity","unit_cost","value_at_risk","likely_unsold_units","verdict":"sells_in_time"|"likely_unsold"}],"alerts":[{"id","kind","status","horizon","value_at_risk":str|null}],"suggested_order_qty":int|null}`. `batches` lists only batches with quantity > 0, soonest expiry first (already expired ones have negative `days_left`). `avg_cost` is quantity-weighted over those batches. `margin_pct` = (sell price - avg cost) / sell price. `alerts` are not-resolved ones. `suggested_order_qty` comes from an open shortage alert.
- `GET /search?q=` (under 2 characters -> empty lists) -> `{"items":[{"item_source_id","name"}],"batches":[{"batch_source_id","batch_no","item_source_id","item_name"}],"suppliers":[{"supplier_source_id","name"}]}`, at most 6 each, case-insensitive contains.

## Assistant (fixed questions, no language model)
`GET /assistant/ask?q=expiring|order|sales_today|dead_stock` (other values -> 422) -> `{"q":..., "data":{...}}`
- `expiring`: `{"by_horizon":{"0"|"30"|"60"|"90":{"value_at_risk","batches"}},"likely_unsold_value","top":[{"item_name","batch_no","days_left","value_at_risk","likely_unsold_value"}]}` (up to 3)
- `order`: `{"items_below_minimum":n,"suppliers":[{"supplier_name","lines","est_total"}]}`
- `sales_today`: `{"today","same_day_last_week","change_pct"}` as in `/sales/overview`
- `dead_stock`: `{"items":n,"value","top":[{"item_name","value_at_risk","last_sold_at"}]}` (up to 3)

## Daily report
- `GET /reports/daily?date=YYYY-MM-DD` (default today) -> `{"date","sales_total","same_day_last_week_total","change_pct","lines","invoices","payment_split":null,"attention":[{"kind","item_name","value_at_risk":str|null}] (top 5 open alerts by value),"currency"}`. `payment_split` is always null: the legacy data model has no payment method yet.
- `GET /reports/daily.pdf?date=` -> `application/pdf`. Every call is logged in `report_run`. A scheduled job also saves the PDF to `REPORTS_DIR` (default `<repo>/reports`, git-ignored) each day at `report_hour` and logs it.

## Live updates
`GET /events` -> `text/event-stream`.
- `event: sync` `data: {"finished_at":"<iso>","rows":{"supplier":0,...,"sale_line":5,...}}` after a successful delta that changed rows.
- `event: alerts` `data: {"kinds":["shortage"]}` after each rules run.
- `: heartbeat` comment every 15 s; `: connected` first.
The bus is in-process, so it works with **one** backend process (as deployed). Behind a proxy, turn response buffering off (the endpoint sends `X-Accel-Buffering: no`).

## Sync and run history (Phase 1)
`GET /sync/status` -> `{"state":"ok"|"late"|"failing"|"never","last_synced_at","seconds_since_last_sync","late_after_seconds","last_delta":{...}|null,"last_reconcile":{...}|null}`, `GET /health` -> `{"status":"ok"}`.

## Phase 4: shift closing, customer credit, supplier dues
All amounts are decimal strings. Entries are made in the companion only. Mistakes are corrected with `void` (the row stays, marked voided). `actor` is free text (no login yet). Shift times are naive local time.

### Shifts (blind cash count)
- `GET /shifts/current` -> `{"shift": null}` or `{"shift": {id, status:"open", opened_at, opened_by, opening_float}}`. While open, NO expected figure is ever returned.
- `POST /shifts/open` `{opening_float?, actor?}` -> 201 shift; 409 if one is already open.
- `POST /shifts/{id}/close` `{counted_cash, non_cash_total?, note?, actor?}` -> the closed shift: `{..., closed_at, closed_by, counted_cash, non_cash_total, sales_total, expected_cash, difference, note}`. `expected_cash = opening_float + sales_total - non_cash_total`; `sales_total` = synced sales between open and close; `difference = counted_cash - expected_cash` (negative = short). 404 unknown, 409 already closed.
- `GET /shifts?limit=` -> closed shifts, newest first.

### Customer credit
- `GET /credit/customers` -> `{total_owed, ageing:{"0_30","31_60","61_90","91_plus"}, customers:[{id,name,code,phone,balance,ageing,oldest_open_charge}]}` sorted by balance, highest first. Payments are applied to the oldest charges first.
- `POST /credit/customers` `{name, code?, phone?}` -> 201 customer summary; 409 duplicate code.
- `GET /credit/customers/{id}` -> summary plus `entries:[{id,kind,amount,entry_date,note,actor,voided}]` newest first.
- `POST /credit/customers/{id}/entries` `{kind:"charge"|"payment", amount>0, entry_date?, note?, actor?}` -> 201 `{id}`.
- `POST /credit/entries/{id}/void`.

### Supplier dues
- `GET /dues/suppliers` -> `{total_due, total_overdue, suppliers:[{supplier_source_id, supplier_name, due, overdue, credit_left, next_due}]}` (overdue first). Payments go to the earliest-due invoice first; an invoice due today is not yet overdue; no due date means never overdue.
- `GET /dues/suppliers/{supplier_source_id}` -> totals plus `invoices[]` and `payments[]` (with `voided`).
- `GET /dues/purchases` -> synced purchases with no invoice yet: `[{purchase_no, supplier_source_id, supplier_name, purchased_on, total}]` (total = sum of quantity x unit cost).
- `POST /dues/invoices` `{supplier_source_id, amount>0, invoice_no?, invoice_date?, due_date?, purchase_no?, note?, actor?}` -> 201 `{id}`; 409 if that supplier's `purchase_no` already has an invoice (purchase numbers repeat across suppliers, so uniqueness is per supplier plus number).
- `POST /dues/payments` `{supplier_source_id, amount>0, paid_date?, note?, actor?}` -> 201 `{id}`.
- `POST /dues/invoices/{id}/void`, `POST /dues/payments/{id}/void`.

Live events: `shift`, `credit`, `dues` are published on `/events` after a change.

## Phase 5: Telegram report and free-text assistant
Both are optional and off until configured in the environment (see `.env.example`).

- `GET /notifications/status` -> `{telegram_configured, ai_enabled}`. Never returns a token or key.
- `POST /notifications/telegram/daily?date=` -> sends the daily summary text and the PDF to the configured chat: `{status:"ok", date}`; 409 if Telegram is not configured; 502 with a message (token scrubbed) if Telegram fails. Every send is logged. Scheduled sends: see "v2: assistant and automation".
- `GET /notifications/log?limit=` -> `[{id, kind, status, detail, error, created_at}]`.
- `POST /assistant/chat` `{question, history?:[{role:"user"|"assistant", content}]}` -> `{answer, tools_used:[{name,input}], refused}`. 503 when `AI_ENABLED` is not true; 502 with a short message when the model service fails. The model answers in the language of the question (Arabic or English). It can call only fixed functions; the current list and answer fields are in "v2: assistant and automation". Every question is logged in `assistant_run`.

## Phase 6: login, roles, activity log, backups, Excel
Roles rank cashier < pharmacist < owner. Every route except `/health` and `/auth/login` needs a login (cookie `pc_session`, httponly, server-side session; `AUTH_REQUIRED=false` is for local development only and acts as an owner named `local`). 401 = not logged in, 403 = role too low. `actor` fields in request bodies are ignored: the recorded actor is always the logged-in username.

| Area | cashier | pharmacist | owner |
|---|---|---|---|
| Home data: alerts, stock, items, search, sales, KPIs, sync status, settings (read), `/assistant/ask`, `/events`, `/notifications/status` | yes | yes | yes |
| Shifts: current, open, close | yes | yes | yes |
| Shift history, orders (suggestions, approve, CSV/Excel), credit, dues, reports and PDF, alert actions, `/assistant/chat`, `/backups/status` | no | yes | yes |
| Void entries/invoices/payments, change settings, send Telegram, users, activity log, backups list/run, notification log | no | no | yes |

- `POST /auth/login` `{username, password}` -> `{username, role, display_name, login_required}` and sets the cookie; 401 wrong login; 429 after 5 failed attempts for a username within 15 minutes (a good login resets the count).
- `POST /auth/logout`, `GET /auth/me`, `POST /auth/password` `{current_password, new_password}` (10+ characters; ends the user's other sessions).
- Owner: `GET/POST /users`, `PATCH /users/{id}` `{role?, active?, display_name?}` (409 if it would leave no active owner), `POST /users/{id}/password` `{new_password}` (ends that user's sessions). The first owner is created with `python -m app.auth create-owner NAME`.
- Owner: `GET /activity?limit=&action=` -> append-only `[{id, at, username, role, action, target, detail}]`. Logged: login, login_failed, logout, password changes, user changes, shifts opened/closed, credit entries and voids, supplier invoices/payments/voids, alert actions, order approvals and suggestion exports, report PDF downloads, settings changes, Telegram sends, backups.
- Backups: `GET /backups/status` (pharmacist+) -> `{state: ok|late|failing|copy_failing|never, last_ok_at, last_error}` (`copy_failing`: the dump is good but the second copy failed); owner: `GET /backups` list, `POST /backups/run`. A nightly job runs at `BACKUP_HOUR` (03:00); files are custom-format `pg_dump` copies in `BACKUPS_DIR`, mode 600, newest `BACKUP_KEEP_COUNT` kept. Restore: `python -m app.backup restore FILE EMPTY_DATABASE_URL` (refuses the live database and any non-empty one).
- Excel: `GET /orders/export.xlsx?supplier_source_id=` and `POST /orders/approve?format=xlsx` (default `csv`); money and quantities are real numbers; approve adds a Total row.

## Phase 7: safer backups, assistant caps
- Backups: `BACKUP_AGE_RECIPIENT` (an `age` public key) encrypts each dump (`*.dump.age`, piped straight from `pg_dump`, no plain file on disk). `BACKUP_COPY_DIR` (compose: `BACKUP_COPY_HOST_DIR`) gets a second copy of every good dump, with the same retention. A failed second copy leaves the run `ok` with a warning in `error` and the status `copy_failing`. `POST /backups/run` also returns `encrypted` and `copy_error`. Restore of an encrypted file: `python -m app.backup restore FILE.dump.age EMPTY_DATABASE_URL KEY_FILE`.
- `GET /assistant/ask?q=order` no longer returns `est_total` to a cashier (counts only); pharmacist and owner still get it.
- `POST /assistant/chat`: per user per day caps on questions and on tokens (input + output) from `assistant_run`; over the cap returns 429 before any model call. Settings `assistant_daily_questions` (default 30) and `assistant_daily_tokens` (default 200000) are owner-editable through `PUT /settings`; 0 = no cap, null = back to the default. The day starts at local midnight. A single answer can pass the token cap once; the next question is then refused.

## v2: features and data source
- `GET /features` (any role) -> `{name:{enabled, reason}}`; reason is `off`, `source`, `deployment`, `not_configured` or `needs:<module>`.
- `PUT /features` (owner) `{name: bool}`. Logged. A switched-off module answers 404 on its routes; its alerts are hidden, not deleted.
- `GET /source` (owner): mapping, synced row counts, read position and unmapped fields per table.
- `POST /source/check` (owner): connects and returns `{ok, error, missing, writable, clock_off_minutes}`; `ok` is false from 5 minutes difference.
- `GET /sync/runs?kind=&status=&limit=` (owner): run history with reconciliation differences.
- Unknown values are `null` (cost, stock, minimum, selling price). `/alerts/summary` adds `alerts_with_unknown_cost`;
  order groups add `lines_without_cost`; stock `health` may be `unknown`.

## v2: inventory planning
- `PUT /items/{id}/rule` (pharmacist) `{reorder_point, pack_size, min_order_qty}`; null = no rule. `GET /items/{id}` returns
  `rule`, `source_min_qty`, `days_of_cover`, `barcode`; batch `verdict` is `sells_in_time|likely_unsold|expired|unknown`.
- `GET /inventory/quality` (pharmacist): source data problems and the sales history used.
- `GET /inventory/forecast-check` (pharmacist): forecast error next to a naive baseline, or `available:false`.
- Alert kinds `stockout_risk` and `overstock`. `POST /alerts/{id}/actions` accepts `outcome`
  (`returned|moved|discounted|written_off|ordered|not_needed|other`); `GET /alerts/{id}/actions` is the history.
- `/alerts/summary`: `likely_unsold_value` is null when unknown for every batch; `unsold_unknown` counts unknown batches.
- `/stock?tab=over`. `/settings` adds `rate_window_days`, `lead_time_days`, `cover_days`, `overstock_days`, `dead_stock_days`.

## v2: orders
- `GET /orders/suggestions`: lines add `reason`, `on_order_qty`, `needed_qty`, `pack_size`, `min_order_qty`, `days_of_cover`,
  `other_prices`, and `over_budget` when a budget is set. Groups add `rule`.
- `POST /orders/approve?format=` `{request_id, supplier_source_id, lines:[{item_source_id, qty, est_unit_cost, on_order_qty}]}`.
  The same `request_id` returns the same order; 409 when the id was used for other content, or the cost or on-order
  quantity changed.
- `GET /orders` history with `state` (`waiting|partly_received|received|late|cancelled|closed|untracked`), receipts and events.
- `GET /orders/{id}/export?format=`, `POST /orders/{id}/cancel` (409 when part arrived), `POST /orders/{id}/close`.
- `GET /orders/budget`, `PUT /orders/suppliers/{id}/rule` `{lead_time_days, min_order_value}`.
- `/settings` adds `on_order_days` and `monthly_purchase_budget` (null for a cashier). Module `price_comparison` is off by default.

## v2: finance
- `GET /reports/period?period=week|month&date=` and `/reports/period.pdf` (pharmacist): `week` = 7 days ending on `date`,
  `month` = the calendar month up to `date`. `incomplete` is true when the source was not read to the end of the period.
  `margin.amount` is null when too few sales have a known cost. `exposure` parts overlap: do not add them.
  `balances` are typed into the companion, not read from the source.
- `/sales/overview`: for a cashier with an open shift today's figures are null and `hidden` is `open_shift`.
- Closed shifts add `sales_may_be_incomplete`.
- `/reports/period`: a running period is compared up to `previous.until`. `series[].total`, `sales.*` and `target.pct` are
  null when those days were not read.
- For a cashier with an open shift, every day from the shift's start is null in `/sales/overview` and `/items/{id}` `sales_14d`.
- Alert payloads leave out `est_unit_cost` and `est_line_total` for a cashier. `/sync/status` `detail` is for the owner only.
- `/alerts/summary` adds `expiring_value`; values are null when no cost is known; `dead_stock` adds `known` and `needed_days`.
- `expired_qty` in `/stock`, `/items/{id}` and order lines: units left out of cover, health and suggestions.
- `GET /alerts/assignees` (pharmacist); `POST /alerts/{id}/actions` `{action:"assigned", assignee}`; alerts add `assignee`.

## v2: assistant and automation
- `POST /assistant/chat` (pharmacist) -> `{answer, tools_used, refused, reason, unverified_numbers, data_until, stale, drafts}`.
  `reason` is `clinical`, `model` or null. `unverified_numbers` are numbers in the answer that the data it read does not
  contain. 429 starts with "Daily limit" or "Monthly limit".
- Tools: `get_sales`, `get_expiring`, `get_shortages` (module `orders`), `get_running_out`, `get_dead_stock`, `get_overstock`,
  `find_item`, `explain_item_risk`, `get_period_summary`, `get_orders_on_the_way`, `get_purchase_budget`,
  `get_customer_credit`, `get_supplier_dues`, `draft_task`, `draft_order`. A result is
  `{"_meta": {source, data_until, stale, unknown, truncated?}, "pharmacy_data": {...}}`; `unknown` lists the null fields.
- `GET /assistant/drafts` (pharmacist, own drafts) -> `[{id, kind: task|order, content, unverified_numbers, created_at}]`.
  `POST /assistant/drafts/{id}/confirm` `{content}` makes the task; 409 when `content` is not the stored draft. An order
  draft is confirmed by sending its `content` to `POST /orders/approve`. `POST /assistant/drafts/{id}/dismiss`.
- `GET /assistant/usage?month=YYYY-MM` (owner) -> `{month, budget_tokens, input_tokens, output_tokens, tokens, questions,
  by_status, answers_with_unverified_numbers, people, models, tools}`. No prices.
- `/settings` adds `assistant_monthly_tokens` (null = no monthly limit).
- Module `tasks` (pharmacist): `GET /tasks?status=open|done|cancelled&assignee=&limit=`, `POST /tasks`
  `{title, note, assignee, due_on}` (201), `PATCH /tasks/{id}` `{assignee?, due_on?}`, `POST /tasks/{id}/done`, `POST /tasks/{id}/cancel`.
- `GET /automation` (owner) -> `{templates, sends, template_modules, tasks, telegram, messages}`; `PUT /automation`
  `{templates?: {name: bool}, sends?: {name: bool}}`. Templates: `weekly_expiry_check`, `remove_expired`, `late_orders`.
  Sends: `daily`, `weekly`, `monthly`, `alerts`. Message `status`: `pending|sending|sent|failed|unknown|skipped`.
- `POST /automation/messages/{id}/retry` (owner): only `failed` or `unknown`, else 409. `unknown` means the answer was
  lost: check the chat first.

## v2: operations (Phase 7)
Owner only, except where noted.
- Every response has `Cache-Control: no-store`. `GET /health` (no login) -> `{status, version}`.
- `GET /system/status` -> `{state, checked_at, version, plan, ai_allowance:{questions, tokens, monthly_tokens}, parts:[{name, state, code, at,
  error, info}]}`. `state`: `ok|warning|failing|off`. `name`: `source`, `reconciliation`, `jobs`, `backups`, `reports`,
  `notifications`, `disk`. `code`: `ok|never|late|failed|stuck|recovered|copy_failed|low_space|no_space|unreachable|
  check_failed|sync_off|module_off|sends_off|unsure`. `unsure`: a message may not have arrived; `info` counts
  `messages_failed` and `messages_unknown`. `at` = when it last worked.
- `GET /retention` -> `{logs:[{key, days, min_days, max_days, rows, oldest}], last_run}`. Keys: `activity` (at least 180
  days, a placeholder), `sessions`, `sync_runs`, `notifications`, `reports`, `assistant` (at least 32, for the monthly limit),
  `drafts`, `tasks`, `messages`. `days: null` = keep everything. Never removed: open tasks, waiting drafts, messages that are
  pending, sending or unknown, and the row of a message whose day could still be queued again.
- `POST /retention/preview` `{periods:{key: days|null}}` -> `{would_remove:{key: rows}}`; removes nothing.
- `PUT /retention` `{periods, confirm}`: 409 without `confirm` when a period is set; 422 below the minimum or for any
  other table. Rows go at night, half an hour after the backup. The newest run of each kind and result is always kept.
- `POST /users/sign-out-all` -> `{ended}`: ends every session except the caller's.
- `POST /auth/login`: 429 also after `LOGIN_MAX_FAILS_PER_ADDRESS` failures from one address in 15 minutes.
- `GET /events` ends when the user is disabled or signed out. `POST /assistant/chat` answers 401 or 403 when the user was
  disabled or got another role while the question was running.
- `PRODUCT_PLAN=core` shows as reason `deployment` in `GET /features`. `GET /settings` returns the assistant limits after
  the installation's ceiling.
