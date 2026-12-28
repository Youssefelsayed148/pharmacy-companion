# v2 Phase 4: financial intelligence (branch `v2-phase-4`)

Tested on FAKE data only.

## What changed
- **Weekly and monthly reports**, on screen and as PDF: net sales, returns, comparison with the earlier period,
  target, purchases against the budget, cash differences, stock value and the parts at risk. Each says which dates it
  covers and how far the pharmacy system was read. What is not known is shown as unknown.
- **Estimated margin:** sales minus the cost of the batches sold. Labelled an estimate, not profit. Hidden when less
  than 95% of sales (placeholder) have a known cost.
- **Unusual changes** by fixed rules: sales up or down 30%, returns of 10% or more, cash short (placeholders).
- **Blind count fixed:** a cashier could see today's sales on Home while the till was open, and so work out the cash
  to report. Today's sales are now hidden from the cashier role until the shift is closed.
- **Late data at closing:** a shift remembers when sales were last read, and warns when that was too long before closing.
- **Typed-in balances** (customer credit, supplier dues) are labelled as such and never added to synced figures.
- **Alerts can be assigned** to a pharmacist or owner.
- Migration 0014, with a downgrade.

## Review of phases 1-4
A separate reviewer read all backend code and reproduced most of its 18 findings on a throwaway database. All are fixed,
with a regression test for nearly all of them in `backend/tests/test_review_fixes.py`. The ones that could have cost
the most:
- An old or closed order could take the delivery of the order that replaced it, so the item stopped being suggested.
- The backend ran in UTC. Outside UTC, sales landed in the wrong day or shift and the cash difference was wrong.
  `PHARMACY_TZ` is now **required** in `.env`, and the connection check compares both clocks.
- If the source suddenly had no sales, the nightly check deleted the last week of sales and reported success. It now stops.
- A cashier could still work out open-shift sales from the item drawer, the sync status and a shift running past midnight.
- Expired units counted as stock and could hide a shortage. They no longer count for minimum, cover, shortage or
  overstock (plan section 6: order from *available* stock). The screens say how many were left out.
- A report on a running day compared a part of today with a full day. It now compares up to the same moment.
- Unknown costs, days not read and dead stock without enough sales history were shown as 0. They are shown as unknown.

## Demo
Report: switch between Day, Last 7 days and Month. As a cashier, open a shift and look at Home.

## Evidence (2026-12-28)
- `bash scripts/test.sh`: 106 backend tests passed, in four parallel groups on throwaway PostgreSQL 16.
- `npm run build` (type check and build): passed. One warning about a file over 500 kB, as before.
- Opened in a browser after Phase 7, together with all v2 screens: see `REPORT_V2_PHASE_7.md`.

## Gate
| Item | Result |
|---|---|
| Native ERP reports reconcile under approved definitions | **Blocked**: needs a pharmacy and its reports |
| No false profit or double counting | Passed on hand-calculated cases |
| Unknown values hidden or labelled | Passed |
| Cashier and owner permissions, blind count secrecy | Passed for sales figures, see the limits |

## Known limits
- Payment split is still unavailable: the payment type is not in the known source data.
- The live stock level is visible to a cashier, so someone who writes stock down before and after a shift can still
  estimate sales. Hiding stock would stop cashiers from doing their work.
- A source change saved late is repaired by the nightly check, so a stock figure can be wrong for up to a day.
- Sales today on Home is still compared with the full same weekday last week (version 1 behavior, in the spec).
- An alert can be passed to someone else but not set back to nobody.
- The non-cash total is still typed by the cashier.
- The stock value is the value now, also when an older period is chosen.
- A month is compared by percentage only with the same number of days. 31 March is not compared with February.
- PDF text is English only.
