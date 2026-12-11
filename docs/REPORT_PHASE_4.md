# Report: Phase 4 (money screens)

All figures come from the FAKE legacy database and hand-made test data, never real data. No currency is assumed.

## What exists
- **Shift closing (blind count).** Open a shift (optional starting cash, free-text name). While it is open no endpoint returns an expected amount. On close the cashier enters counted cash and the card/non-cash total; the system stores `expected_cash = starting cash + synced sales in the shift window - non-cash total` and `difference = counted - expected` (negative = short). Only one shift can be open (database rule).
- **Customer credit.** Customers, charges and payments; balance and ageing buckets (0-30, 31-60, 61-90, 91+ days). Payments are applied to the oldest charges first. Customer code is optional and unique.
- **Supplier dues.** Invoices (typed or created from a synced purchase), payments, due and overdue per supplier. Payments go to the earliest-due invoice first. An invoice due today is not overdue yet; no due date means never overdue.
- **Voids.** Entries, invoices and payments are corrected by voiding (row kept), never deleted.
- **Screens.** Closing, Credit, Supplier dues, two Home insight cards (overdue to suppliers; customers owe), sidebar "Money" group, Ctrl+K entries, phone "More screens" section on Home. Migrations `0006` and `0007` have downgrades.

## How it was checked
- **Backend tests:** 19 pass on real PostgreSQL 16, no mocks (8 new): cash difference by hand (100 + 250.50 - 80 = 270.50 expected; counted 268 = 2.50 short); blind shift with sales before the shift excluded (expected 131.00, difference -1.00); credit ageing by hand (balance 60.00, buckets 30.00 and 30.00); credit void; supplier dues by hand (230.00 / 290.00 due, 40.00 overdue, 50.00 credit left); due-today boundary; billing from a synced purchase (45.00) only once per supplier; the same purchase number from two suppliers.
- **Mutation checks:** flipping the non-cash sign and reversing the oldest-first order each made tests fail. Changing the overdue boundary was NOT caught at first; I added a test for it, and the mutation then fails.
- **Migrations:** 0006 and 0007 upgrade, downgrade and re-upgrade cleanly.
- **Browser (fake data):** 36 behavior checks pass, e.g. float 100, sales 41, card 10, counted 130 gave expected 131 and "Short by 1"; a charge of 100 dated 40 days ago plus a payment of 40 left 60 in the 31-60 bucket and voiding the payment restored 100; supplier invoice 309.87 plus 50 with a payment of 100 gave due 259.87, overdue 209.87. Esc closes drawers; no horizontal scroll on the phone.
- **Accessibility:** axe-core (A, AA, best-practice) clean on 38 states (3 screens x light/dark x desktop/phone, forms, drawers, blind and result views), 0 JavaScript errors.

## Bug found and fixed during verification
Purchase numbers repeat across suppliers in the fake data (116 numbers appear under two or more suppliers). My first rule made `purchase_no` unique across all suppliers, which would have blocked billing the second supplier. Fixed by migration 0007 (unique per supplier plus number) and a test.

## NOT verified / limits
- `docker compose up` (no Docker daemon here). Shift times assume backend and database share a timezone.
- The 91+ day bucket in the browser; a backend restart mid-shift; the full phone navigation flow.
- Non-cash total is typed by the cashier because the legacy model has no payment type (yet).
- No login or roles; `actor` is free text; anyone can void.
- Prototype look not compared pixel by pixel (same as Phase 3).

## Questions for the owner
Does the cashier know the card total at close? Should voiding be owner-only? Standard payment terms for suppliers (to prefill due dates)? Should credit have a limit per customer?
