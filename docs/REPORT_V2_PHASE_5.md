# v2 Phase 5: assistant and light automation (branch `v2-phase-5`)

Tested on FAKE data only, with local stand-ins for the model service and Telegram. No outside service was called.

## What changed
- **Assistant tools per role:** 15 fixed functions instead of 7. Role and module are checked when a tool is offered and
  again when it runs. No SQL, no way to change the pharmacy system. The provider code sits behind one small interface.
- **Answers show their basis:** source, how far the data was read, whether it is old, and which values are unknown.
  Numbers in an answer that are not in the data it read are marked "not confirmed" for the reader.
- **Medical questions** are refused before the model is called when they match a word list; the instructions to the
  model cover the rest. Recorded customer names and phone numbers are replaced before text leaves the PC.
- **Drafts:** the assistant can prepare a task or an order. Nothing happens until the person confirms what is on
  screen. An order draft goes through the normal approval, and nothing is sent to a supplier.
- **Usage:** a monthly token limit for the whole pharmacy, next to the daily limits, and an owner page with questions,
  tokens and refusals. It shows no prices, because none are known here.
- **Tasks screen** for pharmacist and owner: add, assign, finish, cancel. Three automatic tasks: weekly expiry check,
  take expired stock off the shelves, follow up a late order.
- **Telegram messages:** daily, weekly and monthly reports and daily alerts, each sent once. A failed message is tried
  again after 5, 15 and 60 minutes. When no answer came back it is marked "Not sure it arrived" and only the owner can
  send it again.
- Automatic tasks and messages are **off** until the owner switches them on. Migration 0015 keeps the daily report on
  where it was already being sent. It has a downgrade.
- The Phase 4 review fixes are merged in, and the assistant follows them: unknown is never 0.

## Demo
Admin > Automation: switch on "When stock has expired". The task appears in Tasks within 5 minutes (needs `SYNC_ENABLED`).

## Evidence (2026-12-28)
- `bash scripts/test.sh`, after merging Phase 4: 163 backend tests passed, in four groups on throwaway PostgreSQL 16.
- `npm run build` (type check and build): passed, with the known warning about a file over 500 kB.
- Opened in a browser after Phase 7: see `REPORT_V2_PHASE_7.md`. Drafts and free-text AI answers were not.

## Gate
| Item | Result |
|---|---|
| Answers grounded in approved data, no made-up numbers | **Built, not validated**: tool results and the number check are tested; a real model was not |
| No cross-tenant or provider leakage | Passed in tests for customer names, roles and modules. One installation serves one pharmacy |
| Unauthorized requests handled safely | Passed, including made-up tool calls and instructions hidden in an item name |
| Clinical requests handled safely | **Built, not validated**: the word list is tested; the model's own refusals are not |
| Real provider checks with authorized, non-sensitive data | **Blocked**: needs a key, a budget and the owner's approval |
| Agreed questions answered well in Arabic and English | **Blocked**: 28 proposed cases are in `backend/tests/eval_questions.json`; the pharmacist must agree them first |
| Fixed questions work without AI or internet | Passed |
| No duplicate tasks or messages | Passed against the local stand-in; **real Telegram delivery not validated** |

## Known limits
- The number check misses numbers written as words. A wrong small number can also match an unrelated one in the data.
- Name replacement finds only names and phones exactly as recorded, not nicknames or other spellings.
- Item and supplier names do go to the model service, and to Telegram. Both are outside services.
- With an empty `ANTHROPIC_FALLBACK_MODELS` the provider chooses the model that steps in after a refusal.
- Questions asked at the same moment can pass the monthly limit a little.
- Questions are kept in `assistant_run` with no end date. A retention period is still to be decided.
- "Send to Telegram" on the Report screen is separate from the scheduled daily message, so both can arrive.
- Telegram texts are in English only. The new Arabic wording was not reviewed by a native speaker.
- Placeholders to agree: the retry times, the week ending on Friday, 3 days of catch-up, and 2 days to do the weekly check.
