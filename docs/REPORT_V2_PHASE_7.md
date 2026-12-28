# v2 Phase 7: commercial hardening (branch `v2-phase-7`)

Tested on FAKE data only. No outside service was called.

## What changed
- **Updates:** `scripts/update.sh` and `scripts/update.ps1` back up, prove the backup by restoring it, build, migrate, start
  and check. On failure the previous version comes back. If the database must go back too, they ask first and keep the
  replaced database under another name. One version number, shown by `/health` and in Admin > System.
- **Admin > System:** one state per part (source, nightly comparison, jobs, backups, reports, Telegram, disk space), also
  when a job silently stopped, a message failed, or it is not sure that a message arrived.
- **Log periods** set by the owner, with a count before saving. Default: keep everything. Open tasks, waiting drafts,
  unsettled messages and all business data are never removed.
- **Access:** disabling somebody or changing a role now also ends open live streams and running assistant questions.
  "Sign out everyone". A limit on failed logins per address.
- **Plans** `core` and `professional`, and ceilings for AI use, set by hand in `.env`. Default: everything on. The split is
  a **proposal**; nothing is deleted when a module is outside the plan.
- **Offline:** API answers are never cached, a clear message shows when the companion cannot be reached, and a PC without
  internet keeps working with its own companion (before, the page paused itself).
- Found and fixed: `FEATURES_DISABLED` and `MAPPING_PATH` from `.env` never reached the backend in Docker.
- Also fixed: in Arabic, every screen with tabs was laid out left to right.
- Documents: `SUPPORTED_CONNECTORS.md`, `ONBOARDING.md`, runbook, pilot scorecard template. CI workflow, without secrets or deployment.
- No migration was needed.

## Demo
Admin > System. Then stop the backend container: within about 20 seconds the page says so, and it recovers by itself.

## Evidence (2026-12-28, after merging the final phases 4 and 5)
- `bash scripts/test.sh`: 188 backend tests passed, 25 of them new in `tests/test_hardening.py`.
- `npm run build` (type check and build): passed, with the known warning about a file over 500 kB.
- Update drill on a separate Docker stack with fake data, on Windows. Both scripts: good update, nothing to update, missing
  and wrong `PHARMACY_TZ`, new version that does not start, nobody at the keyboard, rollback with consent. Bash only: failed
  build, failed migration, a real update from the Phase 4 database (0014 to 0015) and back.
- Migrations: down to an empty database and up on 0001-0014; 0015 down to 0013 and up with rows present.
- Headless Chrome: System tab in English and Arabic, retention check, offline message, return, no API answer in the cache.

### Browser check of all v2 screens (2026-12-28, separate Docker stack, fake data, headless Chrome)
- 17 pages and all 8 Admin tabs as owner, in English and Arabic, at 1366 and 390 pixels wide; 6 pages as cashier. No
  script errors, failed requests, sideways page scrolling or wrong text direction. Dark theme: Home only.
- Clicked through: approve an order (through the API), add and finish a task, add a customer, open the invoice form,
  open (API) and close a shift, assistant questions in both languages.
- Found and fixed: Home said "Nothing needs your attention" and showed zeros while still loading, or when orders could not
  be loaded; the assistant did not recognize typed Arabic questions; a second quick question made the first answer
  disappear; a cashier saw "about -" per supplier; names and numbers ran together in Arabic Admin tables.
- After the fixes: 188 backend tests, the build and the affected screens were checked again. Frontend fixes have no
  automated tests, because the project has no frontend test setup.

## Gate
| Item | Result |
|---|---|
| Tested restore and rollback | Passed on fake data, in the drill above |
| Isolation | One installation serves one pharmacy; a second source is refused. **No shared deployment exists or was tested** |
| No critical defects | None known on fake data; not validated on a real installation |
| Accurate claims about supported features | Passed: only PostgreSQL, only on fake data (`SUPPORTED_CONNECTORS.md`) |
| No dependency on Phase 6 | Passed: skipped |
| Authorized real pharmacy pilot | **Blocked**: needs a pharmacy, permission and a read-only login |
| Owner accepted reconciliation and business results | **Blocked**: needs the pilot |
| Arabic wording | **Blocked**: needs a native speaker, best a pharmacist |

## Known limits
- **Not run:** the CI workflow on GitHub, the scripts on Linux, an update with encrypted backups, a second-copy drive.
- On Docker Desktop every device has the same address for the backend (seen in the drill). There, 30 wrong passwords from
  one device block sign-in for everybody for 15 minutes. Raise or switch off `LOGIN_MAX_FAILS_PER_ADDRESS` if that is worse.
- Port 8000 of the backend now answers only on the PC itself. Other devices use the dashboard's port, which passes requests on.
- Browser check: the drafts, retention and free-text AI screens were not clicked through; Safari, Firefox and real phones were not used.
- Going back after a successful update hides what was entered since; it stays in the kept database. Telegram messages of
  that day can arrive twice.
- Nobody is called when a part fails: somebody has to open the app.
- Removed log rows stay in older backups. Report PDF files are not removed. Expired sessions were, and are, removed at any login.
- The plan is a setting on the customer's PC, not a protection against changing it.
- Placeholders to agree: 180 days minimum for the activity log, 30 failed logins, the disk limits, the split of the plans.
