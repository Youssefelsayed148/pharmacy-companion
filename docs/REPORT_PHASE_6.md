# Report: Phase 6 (pilot readiness)

Everything below was tested on the FAKE legacy database and hand-made test accounts. No real pharmacy, password or data was involved. Docker was not used.

## What exists
- **Login.** Username and password (argon2 hashes, 10+ characters). Sessions are server-side; the cookie is httponly and only a hash of its token is stored. After 5 failed attempts for a username within 15 minutes the login is refused (a good login resets the count). The first owner is created on the command line; there is no default account.
- **Roles, enforced on every route.** Cashier: Home, Expiry, Stock, Closing (open and close). Pharmacist: also Orders, Credit, Supplier dues, Report, alert actions, free-text assistant. Owner: also voids, Settings, Users, Activity log, Backups, Telegram. The full table is in `docs/API.md`. The recorded actor is always the logged-in user (a name sent in a request is ignored). The last active owner cannot be demoted or disabled. The screens hide what a role cannot use, and a forbidden URL shows a "no access" page with an action.
- **Activity log.** Append-only record of logins (and failures), logouts, password and user changes, shifts, credit entries and voids, supplier invoices, payments and voids, alert actions, order approvals and exports, report downloads, settings changes, Telegram sends and backups. Owner-only screen with a filter.
- **Backups.** A nightly `pg_dump` (03:00) into `BACKUPS_DIR`, mode 600, newest `BACKUP_KEEP_COUNT` kept [placeholder 14]. Every run is logged; a failed or late backup shows as a banner and in Admin. A restore tool refuses the live database and any non-empty one.
- **Excel.** `/orders/export.xlsx` and `approve?format=xlsx`; money and quantities are real numbers and the approved order has a Total row.
- **Admin screen (owner).** Users, Activity, Backups (status, list, Back up now), Settings (currency, daily target, names, report hour).
- **Pilot kit.** `docs/PILOT.md` (install, phone access, day-one tests, backup and restore) and `scripts/verify_compose.sh` for a machine with Docker.
- Migration 0009 (`app_user`, `app_session`, `activity_log`, `backup_run`) has a downgrade.

## How it was checked
- **Backend tests:** 42 pass on real PostgreSQL 16 (15 new) with real `pg_dump` and `pg_restore`: password hashing; login required; the stored session value is a hash and logout ends the session; the full role matrix for cashier, pharmacist and owner; actor comes from the login even when the request names someone else; activity rows have the right user and role and never contain a password; last-owner protection; a disabled user loses access; weak passwords refused; lockout and its reset; a password change ends other sessions; Excel numbers (195.00 + 3.75 = 198.75); a backup restores into a clean database with the same row and is mode 600; restore refuses the live database and a non-empty one; retention keeps only the newest copies; a failed backup is logged and visible.
- **Mutation checks:** dropping the owner-only check on voids, taking the actor from the request, disabling the lockout, storing the raw token, removing the role check and breaking retention each made a test fail.
- **Bug found by the browser check and fixed:** when the backup folder was unusable, the failure was not recorded (the run stayed "running" and the status said ok). Fixed, with a test that fails without the fix.
- **Migration:** 0009 upgrades, downgrades and re-upgrades.
- **Frontend:** build passes. axe-core (A, AA, best-practice) clean on 160 states (Login, Home, Stock, Closing, Orders, Credit, Dues, Report, four Admin tabs and the no-access pages, as logged-out, cashier, pharmacist and owner, English and Arabic, light and dark, desktop and phone), 0 JavaScript errors. 38 of 38 behavior checks pass, including: wrong password, the 429 lockout, landing back on the requested URL after login, a cashier seeing no restricted screens and making no forbidden requests, no void controls for the pharmacist, the owner creating and disabling users and being blocked from demoting the last owner, change password, logout, an expired session returning to Login, a backup created from the screen, the failure banner (shown to pharmacist and owner, not to the cashier), and an approved Excel order opening in openpyxl with a Total equal to the sum of its lines. Seven screenshots were viewed (English and Arabic).

## NOT verified
- `docker compose`, nginx, and the backup tool inside the container (Debian 13 base with pg_dump 17 against the postgres:16 server). `scripts/verify_compose.sh` is untested.
- A real pharmacy network, a tunnel over https (`COOKIE_SECURE`), and phone navigation beyond the screenshots.
- Arabic wording (first draft). On phone, the Users table scrolls sideways.

## Limits and risks
- Backups stay on the PC unless copied by hand; no off-site copy; the dump files are access-controlled but not encrypted (use disk encryption).
- No password-reset email (the owner resets); lockout is per username; CSRF protection relies on SameSite cookies; sessions last 12 hours; only three fixed roles.
- The cashier sees the fixed-question assistant answers, which include order totals.

## Questions for the owner
Who gets which role? How many backup copies, for how long, and where is the second copy kept? Is a 12-hour session right? Is the cashier allowed to see order totals?
