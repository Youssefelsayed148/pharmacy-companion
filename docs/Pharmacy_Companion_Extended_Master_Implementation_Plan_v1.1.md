# Pharmacy Companion Extended
## Master Implementation Plan — v1.1 (Focused Commercial Extension)

**Owner:** Youssef El-Sayed  
**Portfolio:** CompanyOS Projects  
**Revised:** 24 December 2026  
**Repository:** https://github.com/Youssefelsayed148/pharmacy-companion  
**Status:** Focused direction approved; implementation and pilot readiness pending.  
**Supersedes:** v1.0's broader feature-expansion roadmap.

## 1. Product mandate

Enhance the existing Pharmacy Companion into a practical, commercially valuable **read-only intelligence and automation companion** for existing pharmacy management systems.

The ERP remains the primary system of record. The companion interprets authorized ERP data, highlights losses and opportunities, predicts operational problems, and helps owners and pharmacists take informed action. It does not replace billing, dispensing, accounting, purchasing transactions or inventory movements.

The product already has a useful foundation. We will improve the value, accuracy and reliability of existing functionality before adding anything new.

### Value-first development rule

A proposed feature enters implementation only if it:
- Addresses a specific, demonstrated pharmacy pain point.
- Produces a measurable benefit: reduced loss, optimized capital, improved stock availability, time saved or better decision quality.
- Does not duplicate the existing ERP unnecessarily.
- Can run reliably with available, authorized data.
- Has a clear user action and testable acceptance criterion.
- Justifies ongoing maintenance and integration cost.

If an existing rule, report or screen can solve the problem, improve it instead of building another module. Prefer simple explainable calculations over AI when they suffice. Prefer one controlled assistant over multiple independently operating agents. No architectural complexity in anticipation of hypothetical demand.

## 2. Product boundaries

**Hard constraints**
1. No direct legacy database writes, DDL, triggers, schema changes, vendor software modifications or licensing bypass.
2. Owner/vendor-approved, least-privilege read-only data access. Existing ERP remains operational if the companion fails.
3. Complementary drafts, approvals, tasks, shift counts, supplemental records and settings reside in the companion's separate database; they are not automatically posted ERP transactions.
4. Actual sales, purchases, stock and ledger records come from the ERP; show data freshness and uncertainty. Missing data is unknown, not zero.
5. All features have server-enforced configuration gates and permissions; hidden means unavailable to UI, URLs, APIs, jobs, export, search and AI.
6. AI tools are scoped and controlled; external commitments, sensitive exports and other consequential actions require authorized human approval. No arbitrary SQL or autonomous clinical decisions, medication advice, prescribing or dispensing.
7. No real business or patient data in source control, fixtures or logs; vendor authorization and privacy requirements must be checked before onboarding. Keep AI optional; never transmit sensitive data to an unapproved provider.

| ERP responsibility | Companion responsibility |
|---|---|
| Sales, invoices, billing and dispensing | Sales insights and anomaly alerts |
| Stock, batches and actual stock movements | Expiry, shortage and inventory optimization |
| Actual purchase/order records | Purchasing recommendations, drafts and matching |
| Official financial records | Operational financial intelligence and reconciliation |
| Staff and customer records | Optional existing companion workflows, not duplicate ERP management |

Authorized vendor write APIs are not in this plan; any future write integration requires a separately approved scope and safety review.

## 3. Existing foundation and reuse

Do not restart or replace the current repository. Keep Python/FastAPI, SQLAlchemy, Alembic, PostgreSQL, React/TypeScript/Vite, Docker Compose, Nginx, mobile PWA and Arabic/English RTL.

| Existing component | Focused improvement |
|---|---|
| PostgreSQL source adapter and YAML mapping | Reusable connector interface, optional capabilities, real ERP qualification |
| Polling, cursors and reconciliation | Stable incremental sync, drift/failure handling, data provenance |
| Dashboard, stock and expiry screens | More accurate insights, prioritization, actionable recommendations |
| Shortage and supplier order suggestions | Better reorder logic, purchasing budget and explainable drafts |
| Sales and daily report | Meaningful comparisons, accurate finance metrics and useful reports |
| Shift closing, customer credit, supplier dues | Retain existing capabilities; fix reliability and data duplication; optional per tenant |
| Fixed questions and Claude assistant | Grounded, scoped assistant with provider abstraction and limited workflow tools |
| Auth, audit, backups, Telegram | Harden existing implementations and verify deployment/restore |

Repository review evidence: original phases 1–7 documented as implemented, 50 backend tests reported at Phase 7. Later report replacement and restore compatibility changes were not followed by a documented full backend rerun. Real ERP connection, reconciliation, genuine AI and notification provider calls, and real pharmacy installation remain unverified. Only PostgreSQL source adapter is implemented. The mapping requires all six standard tables; IDs are not source/tenant scoped; open shift and scheduling assumptions are single-installation; expiry applies item demand separately to each batch. Fix these where relevant rather than introduce unneeded systems.

References: [README](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/README.md), [SPEC](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/docs/SPEC.md), [STATE](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/STATE.md), [PILOT](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/docs/PILOT.md), [adapter](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/backend/app/adapters/postgres.py), [model](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/backend/app/models/standard.py), [expiry](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/backend/app/rules/expiry.py), [assistant tools](https://github.com/Youssefelsayed148/pharmacy-companion/blob/main/backend/app/assistant/tools.py).

## 4. Focused scope: four commercial pillars

### 4.1 Inventory intelligence — primary selling point

Enhance the existing expiry, stock and dead-stock screens rather than create a second inventory management system.

- Correct expiry forecast for multiple batches: allocate expected demand across competing batches, earliest expiry first when appropriate; disclose assumption and distinguish actual exposure from expected unsold cost.
- Prioritize expiry by days remaining, quantity, cost and expected unsold value; recommend staff review of eligible returns and rotation. Never recommend sale of expired stock.
- Forecast shortage/stockout and overstock using sales velocity, days of coverage, lead time and recent inventory data.
- Detect dead stock and slow-moving stock; quantify capital tied up, rank opportunities and track reviewed/handled outcomes.
- Use a simple moving-average or naive baseline and evaluate demand forecasting against it. Add seasonality/intermittent-demand handling only if historical data and backtests support it.
- Add per-product configurable reorder point, relevant pack/unit constraints, and optional ABC/XYZ classification if valuable.
- Data quality alerts (missing batches, negative stock, unreliable costs, stale data), barcode/item search and evidence links.
- Existing stock dashboard remains the primary UI. Show top actions: review an expiring batch, inspect shortage, prepare order, review overstock. The ERP remains responsible for actual inventory corrections and movements.

**Value measures:** actual expired inventory loss, stockout events, stock capital, forecast error, actionable alert resolution, time spent reviewing stock. Record baseline; do not promise reductions without a pilot.

### 4.2 Smart procurement — primary selling point

Extend the existing supplier-grouped suggested orders and exports.

- Suggest what, when and how much to order from available stock, demand, lead time, minimum quantities, order constraints and purchasing budget.
- Show the calculation, assumptions, expected cost and underlying source evidence. If cost or demand unavailable, disclose and permit staff review rather than guess.
- Draft quantities editable by authorized staff; approval/export history retained.
- Where multiple verified suppliers and prices exist, compare normalized pack cost, availability, lead time and terms; otherwise use current supplier mapping.
- Consider current on-order quantities only when reliable; avoid recommending duplicate orders.
- Lightweight order lifecycle: suggested → edited → approved → exported → optionally matched with ERP purchase receipt. No vendor commitment by AI, automated purchase placement or ERP posting.
- Optional quotation, document matching and supplier performance only with actual data and proven demand.
- Use existing supplier dues and purchase records where meaningful; do not build a procurement ERP.

**Value measures:** order preparation time, emergency stockouts, unnecessary replenishment, purchase variance, verified supplier price opportunities.

### 4.3 Financial intelligence — primary selling point

Improve the current owner dashboard and reports. Do not build full accounting.

- Revenue trends, period comparisons, returns and discounts where source semantics are validated.
- Gross profit/product contribution only if realized cost and required fields are reliable; separate estimated margin from actual profit and hide unsupported metrics.
- Value of expiring, dead and overstocked inventory; inventory capital efficiency.
- Supplier payables/customer credit ageing if available; preserve manual companion source mode as explicitly separate, never add manual and ERP balance figures together.
- Retain blind shift counts, cash discrepancies and shift history. Obtain actual payment split where mapped; if stale or missing, flag uncertainty; no invented balances.
- Daily/weekly/monthly owner reports and simple budget comparisons; optional cash-flow scenario based on approved inputs only.
- Highlight unusual changes for staff review; use deterministic rules first. No automatic payments, tax filing, ledger entries, payroll, statutory statements or expense-management suite.
- Dashboard keeps existing concise cards and drill-downs. Show data period, currency, source, completeness and actionable priorities.

**Value measures:** reporting time, financial discrepancies reviewed, accuracy versus native ERP reports, visibility of capital and gross profit where measurable.

### 4.4 AI Copilot and lightweight automation — primary selling point

Extend, not replace, the existing assistant with a single conversational entry point and a typed registry of authorized tools.

- Keep deterministic quick questions operational offline. Free-text Arabic/English assistant optional by tenant.
- Answer cross-module business queries using real tool results, with source, branch, timestamp, calculations and clear caveats.
- Explain why stockouts or expiry risks occur, compare purchasing scenarios, summarize financial changes, generate an owner action plan and draft purchase recommendations.
- Reuse appropriate patterns from Business Mind/Retrivo only after review of their code and commercial reuse authorization; no dependency on those full products.
- Provider-independent gateway for approved OpenAI, Anthropic or open-weight providers where needed; select configured models, honor data policies, budget, request limits and fallback allowlists. Keep current Anthropic support first; do not build a large model router unnecessarily.
- Tools enforce authenticated tenant, branch, role, feature entitlement and data freshness. Use deterministic domain services for arithmetic, not model-generated SQL.
- Assistant may prepare suggestions, reports, tasks and draft documents inside companion; human approval binds exact payload for consequential actions. No external commitments or unrestricted agents by default.
- Evaluate real business questions and Arabic/English variants, conflicting tool results, ambiguity, source stale/missing, prompt injection, prohibited clinical requests and cross-tenant attempts.
- Scheduled reports, threshold alerts, deduplicated notifications and simple approved workflow templates. Retain optional Telegram owner reports; no generic visual automation builder.
- Log tool calls, model selection, usage, failures and approvals using privacy-minimized retention; never send sensitive data by default.

**Value measures:** verified answer accuracy, grounded evidence, time saved, useful recommendations acted on, cost per conversation, safe behavior in negative tests.

## 5. Secondary features: keep, simplify or defer

| Functionality | Decision |
|---|---|
| Universal ERP integration, existing dashboard, secure access, backups | Essential enabling foundation |
| Task assignment and alert resolution | Lightweight extension of existing action states; no HR platform |
| Shift closing | Retain, fix and make optional; no scheduling/payroll expansion |
| Customer credit and supplier dues | Retain as optional existing records and reconciliation insights |
| Daily reports, notification center and Telegram | Retain; improve reliability, evidence and control |
| Document intelligence | Optional P2: supplier invoices/quotes/receipts; not required for launch |
| Multi-branch views and transfers | Optional P2 after single-pharmacy proof; essential only for actual chain sale |
| Full CRM, loyalty, customer segmentation, patient portal | Excluded |
| POS, dispensing, ERP replacement, official accounting, HR/payroll | Excluded |
| Customer pharmaceutical ordering/promotion channels, clinical advice | Excluded |
| Visual workflow builder, separate agents by domain, native mobile app | Deferred; no implementation without evidence |

Optional document intelligence: validate files, extract invoice number/date/supplier/line quantities/price/total, detect duplicates, match ERP records, route low-confidence fields to human review and preserve evidence. Reuse AI Voice Extractor only if suitable and authorized. Save verified documents to companion, never post to ERP. No patient prescriptions or clinical documents.

Optional multi-branch: tenant/branch scoped reads, consolidated dashboard where metrics compatible, product identity crosswalk, transfer recommendations and central purchasing suggestions. Actual transfers processed only in ERP; confirmation observed through sync. Do not build a separate branch ERP.

## 6. Lean technical architecture

```
Existing ERP/POS (unchanged, authoritative)
 -> authorized read-only adapter / supported read API / approved export
 -> connector + versioned mapping + validation + bounded sync/reconciliation
 -> companion PostgreSQL normalized model and separate companion records
 -> inventory / procurement / finance domain services + existing rules
 -> FastAPI + role/feature policies + one controlled AI assistant
 -> existing React dashboard / mobile PWA / optional reports and notifications
```

Retain modular monolith and current deployment unless measured need justifies change. Local-first operation with optional private remote access. Hybrid managed deployment with dedicated customer service and local gateway only when requested and qualified; core remains operational without external AI or cloud. No shared multi-tenant SaaS infrastructure, distributed queues, microservices, standalone orchestration platform or cloud gateway build as mandatory v1 launch blockers. Design scoped data and replaceable interfaces so later expansion is possible.

### 6.1 Integration and data contract

- Connector interface: authorized discovery, capability check, incremental/snapshot read, source totals, bounded batches and health.
- PostgreSQL first; add actual ERP engine (SQL Server, MySQL/MariaDB, Firebird, vendor API or approved file export) only when customer demand and permitted connectivity are confirmed.
- "Any ERP" means adaptable through validated connectors; not universal compatibility without access. Maintain supported ERP/version/data-capability matrix.
- Versioned mappings with optional tables/fields; safe reviewed transformations, explicit units, timestamps, currencies, discounts and returns. No generated arbitrary SQL.
- Record source connection, original IDs, branch/tenant identity, observed time, event time, provenance, mapping version and data quality. Use scoped identifiers and cursor/checkpoint keys; migrate existing single-site data incrementally.
- Transactional idempotent upserts, overlap windows, bounded reconciliation, backoff, timeouts and stale/error indicators. No unsafe CDC or source schema changes. Catch late/deleted rows only through observable reliable source semantics.
- Pilot compare ERP native reports with companion totals and shelf samples; resolve differences before enabling affected metrics. Unknown cost/payment/batch fields disable dependent insights.

### 6.2 Feature toggles and roles

- Registry of module capabilities with tenant/deployment overrides, optional branch scoping, role permission and source-readiness checks. Default existing features remain available where authorized.
- Disabled features hidden in navigation/search/quick actions and refused in services/API/jobs/reports/AI tools; configuration changes audited. Preserve historical records under retention rules.
- Existing cashier/pharmacist/owner roles retained initially with targeted permission improvements; custom roles only if needed by pilot/chain customers.
- Separate tenant installations first; scope IDs and authorization to prevent future collision. Shared deployment only after explicit isolation testing and demand.
- Admin shows connection health, source capabilities, features, settings, thresholds and AI limits. Avoid a complicated control plane.

### 6.3 Reliability and privacy

- Read-only credentials and minimal permissions proven with tests; limit source query duration, batch size, load and connection count.
- Auth, session security, rate limiting, sensitive-access/export/approval audit; protected secrets and provider data policies.
- Private network or approved encrypted outbound transport, no exposed legacy database. Verify secure remote access and backups.
- Real backup/restore drills and version compatibility, migrations with rollback strategy, approved retention periods and secure files.
- Monitor source freshness, reconciliation, failed jobs, backups, notifications and model usage; handle stale data safely.
- Keep synthetic fixtures and tests; no real customer records in repo or logs. Review vendor and applicable privacy requirements with responsible owner/professionals.
- CI regression tests, typecheck/build, Docker smoke, migrations and targeted security/negative tests. No blanket coverage target; test meaningful business rules and risk.

## 7. Implementation roadmap (8 phases)

These extension phases are distinct from the original repository phases 0–7. No existing functionality is erased merely because it is now optional. Each milestone has deliverables, acceptance evidence and explicit go/no-go. Security and tests run throughout.

### Phase 0 — Audit, stabilization and pilot readiness

- Review repository baseline, create checkpoint, confirm original features, resolve known stand-in report and pg_dump restore compatibility concerns.
- Rerun existing backend suite, frontend build/type-check and clean Docker start, login, report, backup and restore tests.
- Test rules with returns, deleted sales, late records, multiple expiry batches, missing costs and dead stock; retain reproducible fake data.
- Update STATE.md and prepare pilot connector discovery/read-only authorization checklist.
- Establish actual owner/vendor contact, first ERP engine and access if available.

**Gate:** green targeted regression and end-to-end tests, known limitations documented, real ERP connection either authorized or marked blocked. No claims of production readiness from synthetic tests.

### Phase 1 — Commercial foundation and ERP connectivity

- Keep current UI/backend; formalize connector interface, flexible mapping/capability checks, scoped IDs and incremental checkpointing; add only the first real ERP adapter.
- Implement feature registry, tenant/deployment settings, role enforcement and source capability gating. Dedicated installation first; migration from existing state without data loss.
- Health/freshness/status and reconciliation drill-down, secure configuration and installer/runbook.
- Qualify one authorized customer's actual data; benchmark read impact and compare native ERP sales/stock/batches/purchases against source semantics.

**Gate:** no source writes; no adverse operational impact; signed-off data comparison; missing capabilities blocked; disabled modules inaccessible through all entry points. Real data validation is required for commercial launch.

### Phase 2 — Inventory and predictive intelligence

- Correct multi-batch demand allocation and cost risk.
- Improve actionable expiry/stockout/overstock/dead-stock indicators, days coverage, prioritization and simple backtested forecasts.
- Extend existing Home, Expiry and Stock screens; configurable thresholds, action history and evidence.
- Pilot quantify baseline holdings/expiry/shortage and feedback.

**Gate:** hand-calculated scenarios match; allocated sales never exceed demand; data gaps explicit; forecast compared with naive baseline and retained only when useful; staff can act without extra workflow burden.

### Phase 3 — Intelligent procurement and supplier management

- Improve formulas, ordering constraints, coverage, budget and supplier grouping.
- Add comparisons only where validated supplier price data exists; approval/export and optional receipt matching.
- Track duplicate suggestions, actual purchase outcomes and staff overrides without posting ERP records.

**Gate:** quantities/cost correct, assumptions visible, no duplicate action on replay, no purchase commitment without explicit approval; demonstrate time saved over existing workflow.

### Phase 4 — Financial intelligence and owner dashboard

- Refine sales comparisons, inventory exposure, gross profit where source permits and meaningful daily/periodic reports.
- Stabilize existing shift closure/credit/dues, source-mode distinction, stale data and discrepancies.
- Lightweight task/alert action states; only useful metrics appear on main dashboard.

**Gate:** native ERP reports reconcile under approved definitions; no false profit or double counting; unknown values hidden/labeled; cashier and owner permissions and blind count secrecy verified.

### Phase 5 — AI Copilot and automation

- Reuse existing assistant, refactor into scoped tools and deterministic services; provider selection, privacy policy, usage budgets and audit.
- Arabic/English evidence-grounded Q&A and report/action drafts. Evaluate before expanding autonomy.
- Simple alerts/reports/task templates and approved companion workflows with dedup/retry; no ERP writes.

**Gate:** factual grounding in approved data, no cross-tenant/provider leakage or fabricated numbers; unauthorized and clinical requests handled safely; real provider checks use authorized non-sensitive data; fallback to deterministic assistant works.

### Phase 6 — Demand-gated optional expansion

- Multi-branch only if a real customer requires it: branch scopes, identity crosswalk, consolidated metrics, transfer/purchase recommendations and independent health.
- Document extraction only if supplier paperwork is a demonstrated pain: invoice/quote ingestion, arithmetic and duplicate checks, confidence, human correction and ERP record matching.
- Build either, both, or neither depending on measured benefit. Preserve feature toggles and deployment simplicity.

**Gate (if implemented):** branch totals reconcile and data remains isolated; outage isolated per source; documents never automatically post; low-confidence inputs require review; ROI acceptance based on actual customer workflow. Optional phase can be skipped without blocking launch.

### Phase 7 — Commercial hardening and launch

- Validate installer, updates, recovery, monitoring, owner support, data retention and access revocation.
- Pilot outcome review, final acceptance and supported connector matrix. Verify Arabic/English, desktop/PWA usability, degraded/offline behavior and onboarding.
- Keep simple subscription entitlements, AI allowance and optional add-ons, manual administration initially; build billing automation only when useful.
- Launch gradually: one validated pharmacy → additional validated ERP systems → chain clients as supported.

**Gate:** authorized real pharmacy pilot; no critical defects; tested restore/rollback and isolation; owner accepted reconciliation and business results; accurate claims about supported features; no requirement for optional Phase 6 features to complete.

## 8. Commercial value and acceptance

### Pilot scorecard
Set a baseline and comparable measurement window before enabling recommendations. Agree thresholds with owner after source inspection; no invented guarantees.

| Outcome | Measurement |
|---|---|
| Less expiry loss | Actual expired/returned inventory cost, distinguish from estimated exposure |
| Better availability | Stockout events/duration for reliable key products |
| Less capital tied up | Comparable inventory value and dead-stock capital |
| Faster purchasing | Time to prepare and review order suggestions |
| Financial visibility | Report preparation and cash discrepancy review time; source reconciliation |
| Useful AI | Correctness and evidence on agreed real questions, cost and time saved |
| Integration quality | Reconciliation, sync lag, source performance, failure recovery |
| Adoption | Owner uses actionable dashboard; staff resolves verified issues |

Measure seasonality and other changes; avoid attributing all improvement to companion. Pilot duration, support, pricing and success objectives agreed separately.

### Simple packaging (proposed)
- **Core:** validated ERP integration, owner dashboard, expiry/stock, basic purchasing, reports.
- **Professional:** advanced inventory/purchasing, finance insights, AI allowance, approved automations.
- **Optional add-ons:** extra ERP integrations, dedicated hosting/support, branches, document processing and AI usage.

Start with setup/integration fee plus recurring subscription. Validate pricing against client outcomes, hosting, AI and support costs. No complex subscription system until business scale warrants it.

## 9. Delivery discipline and scope control

- Keep existing repository and architecture; after owner approval, commit this plan under docs/. Preserve original SPEC.md, AGENTS.md and STATE.md history; align implementation guidance only with approved changes.
- Implement on scoped branches; checkpoint current baseline, avoid wholesale rewrite; run meaningful regression tests and update STATE.md with actual outcomes.
- Every milestone includes user outcome, scope, data requirements, change list, migration/rollback, test evidence, known limitations and demo. No completion claim without verification.
- Every feature proposal must state pain, evidence, reuse option, expected outcome, effort, maintenance cost and whether it duplicates an existing ERP feature. Owner decides before new scope enters implementation.
- Maintain a small deferred backlog, not an expanding commitment list.
- Accept release without optional multi-branch/document features if single-pharmacy value and reliability are demonstrated.

**Next step:** approve the revised implementation baseline, commit it to the existing repository when explicitly requested, and begin Phase 0. Identify the first real pharmacy for data validation when possible. Do not build new modules before stabilizing and testing the current product.

**Success criterion:** a simple, reliable companion that helps a pharmacy operate more profitably and efficiently using the system it already has.
