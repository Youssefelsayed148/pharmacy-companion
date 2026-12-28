# v2 Phase 2: inventory intelligence (branch `v2-phase-2`)

Tested on FAKE data only.

## What changed
- **Expiry:** the batches of one item now share its sales; the earliest date sells first. Before, each batch was
  judged as if it got all the sales, which hid stock that will not sell. Expired stock is its own verdict.
- **Sales pace:** with less than 7 days of sales history it is unknown. With a history shorter than the window, the
  pace is taken over the days that exist, not diluted.
- **New alerts:** running out (above the minimum, but ending within the lead time) and too much stock.
- **Per item:** reorder point, units per pack, smallest order. Stored in the companion only (migration 0012, with a
  downgrade). Pack and smallest order are used from Phase 3.
- **Outcomes:** closing an expiry alert asks what was done; the history is in the item drawer. "Discounted" is
  refused for expired stock.
- **Stock screen:** "Too much" and "Data checks" tabs, "Lasts" column. Data checks list source problems and compare
  the forecast with a simple guess on past periods.
- **Admin > Settings:** the planning days are editable. The first values are placeholders.
- Search finds an item by its exact barcode, when the mapping has one.
- `scripts/test.sh` runs the test files in parallel groups, each with its own throwaway database.

## Demo
Expiry: open "Why" on a batch of an item with several batches. Stock > Data checks. An item > Ordering rules.

A development database made before this phase has no `Barcode` column: run the fake data generator again.

## Evidence (2026-12-28)
70 backend tests pass (10 new in `tests/test_inventory.py`). Frontend type-check and build pass.

## Gate
| Item | Result |
|---|---|
| Hand-calculated scenarios match | Passed on fake data |
| Allocated sales never exceed demand | Passed (500 random cases, checked at every expiry date) |
| Data gaps explicit | Passed: unknown cost, pace and stock show as unknown |
| Forecast compared with a naive baseline | **Built, not validated**: random fake sales say nothing about real demand |
| Staff can act without extra workload | **Not validated**: needs pharmacy staff |
| Pilot baseline of holdings, expiry, shortages | **Blocked**: needs a pharmacy |

## Not built
Seasonality and ABC/XYZ classes: the plan allows them only if real data supports them.

## Proposed wording for SPEC section 7 (needs your approval, not applied)
> **Will it sell in time:** the batches of an item share its expected sales, earliest expiry first. Units a batch can
> sell = min(its quantity, max(0, floor(daily rate x days left) - units already allocated to earlier batches)). The
> rest is likely unsold. The daily rate is the units sold in the last 30 days divided by 30, or by the days of sales
> history when there are fewer. With under 7 days of history it is unknown. Expired batches are shown as expired and
> never counted as sellable.
>
> **Running out:** an item at or above its minimum whose stock lasts no longer than the lead time.
> **Too much stock:** a selling item with more than the configured days of stock (placeholder 120).
