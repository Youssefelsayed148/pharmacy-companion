# v2 Phase 3: smart procurement (branch `v2-phase-3`)

Tested on FAKE data only.

## What changed
- **Suggestions** use the item's pack size and smallest order, the supplier's own lead time, and what is already on
  order. Items about to run out are included. The most urgent line comes first; "Why" shows every number.
- **Orders are tracked:** suggested, changed, approved, exported, then matched with the purchases that later appear in
  the pharmacy system, or cancelled or closed by staff. The history shows suggested, ordered and received quantities,
  expected and actual cost, and who did what.
- **No duplicates:** a repeated request returns the same order. If someone already ordered the item, or the cost
  changed, the approval is refused and the screen reloads.
- **Budget:** an optional monthly purchasing budget shows bought, on order and left. It warns; it never blocks.
- **Price comparison** of past purchases per supplier. Off by default: switch it on only after checking that costs
  are per the same unit.
- Migration 0013, with a downgrade.

## Demo
Orders: change a quantity, approve, then open "Approved orders". The item now says "on order" and suggests 0.

## Evidence (2026-12-28)
80 backend tests pass (10 new in `tests/test_orders.py`). Frontend type-check and build pass. The screens were not yet
opened in a browser.

## Gate
| Item | Result |
|---|---|
| Quantities and cost correct | Passed on hand-calculated cases |
| Assumptions visible | Passed: "Why" lists stock, on order, pace, lead time, pack, smallest order |
| No duplicate action on replay | Passed, including four approvals at the same moment |
| No purchase commitment without approval | Passed: nothing is sent to a supplier; staff approve and send the file |
| Time saved over the existing workflow | **Blocked**: needs pharmacy staff |

## Known limits
- "On order" means approved in the companion. It cannot know that staff really sent the file.
- An approved order stops counting after 30 days (placeholder, editable) and its items are suggested again.
- A purchase is matched by item, supplier and date, not by an order number.
- `POST /orders/approve` now needs a `request_id`.
- Orders approved before this version show as "Not tracked".

## Proposed wording for SPEC section 7 (needs your approval, not applied)
> **Order suggestion:** units needed = daily rate x (lead time + cover days) - stock - already on order, never below
> what restores the minimum; then raised to the smallest order and rounded up to whole packs.
