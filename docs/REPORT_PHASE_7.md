# Report: Phase 7 (safer backups, assistant caps)

Everything below was tested on the FAKE legacy database, test accounts and a local fake of the model service. Docker was not used. No real key, drive or model call was involved.

## What exists
- **Encrypted backups (optional).** With `BACKUP_AGE_RECIPIENT` set to an `age` public key, each dump is piped from `pg_dump` straight into `age`, so no plain copy is written to disk. Files end in `.dump.age`, mode 600. Only the public key lives on the pharmacy PC; the owner keeps the private key file offline. Restore needs that key file; a wrong or missing key is refused with a clear message. A malformed key is a recorded failure and leaves no file. Without the setting nothing changes.
  - Design note: I used an `age` public key instead of a passphrase because passphrase mode of `age` needs a terminal, and a public key keeps the secret off the PC.
- **Second copy (optional).** With `BACKUP_COPY_HOST_DIR` (compose) / `BACKUP_COPY_DIR`, every good dump is also copied to another folder (USB drive or network share), written under a temporary name and renamed, mode 600, same retention. If the copy fails the backup itself stays `ok`, but the status becomes `copy_failing`: a warning banner for pharmacist and owner and a chip in Admin > Backups. The next good copy clears it.
- **Cashier assistant answers.** The fixed "what to order" answer no longer includes supplier order totals for a cashier (counts only). Pharmacist and owner are unchanged.
- **Assistant caps.** Per person per day: a question cap and a token cap, both owner-editable in Admin > Settings (placeholders 30 questions and 200000 tokens, 0 = no cap). Over the cap, the person gets a clear message and no model call is made. Migration 0010 adds `assistant_run.username` (with a downgrade).
- English and Arabic strings for all of the above; `docs/PILOT.md`, `docs/API.md`, README and `.env.example` updated. The backend image now also installs `age`.

## How it was checked
- **Backend tests:** 50 pass on real PostgreSQL 16 (8 new in `tests/test_phase7.py`) with real `pg_dump`, `pg_restore` and `age`: an encrypted dump has no plain `PGDMP` header and no plain file beside it, and restores with the right key and not with a wrong or missing one; a bad key is a recorded failure; plain and encrypted files are pruned together; the second copy is private, pruned and leaves no `.part` file; a failing second copy keeps the dump, warns, and clears on the next good copy; a cashier never receives the order total while a pharmacist does; the question cap is per person, per day (yesterday does not count), and stops before the model is called; the token cap and the 0-means-no-cap rule; owner-only settings and input validation.
- **Mutation checks (8, all caught):** encryption skipped; cashier sees totals; question cap off; token cap off; cap counting everyone; second copy never pruned; copy failure hidden; restore without a key allowed.
- **Migration:** 0010 upgrades, downgrades to 0009 and re-upgrades.
- **Browser (real backend, Chromium):** logged in as owner with an unusable second-copy folder: the Home banner and the Backups chip show the copy warning in English and Arabic; the two new Settings fields reject "abc", save numbers, and show them after a reload. 0 JavaScript errors apart from the expected 401 before login. Frontend build passes.

## NOT verified
- `docker compose`, the image with `age` installed, and `scripts/verify_compose.sh` (no Docker here). The `age` package name in Debian 13 was not installed from the Dockerfile.
- A real USB drive or network share (unplugged or full).
- A real model call, so the token numbers come from the fake service's usage field.
- axe-core was not re-run for the two new Settings fields and the new banner text (they reuse existing components).
- The Arabic wording is a first draft.

## Limits
- The token cap is checked before each question, so one long answer can pass it once.
- Encryption protects the files, not the live database. Losing the private key file means encrypted backups cannot be opened.
- Per-address login limits and a data-retention job were not built (not in the approved set).

## Questions for the owner
- Where does the second copy go (drive or share), and who keeps the private key?
- How many questions and how much text per person per day is acceptable (placeholders 30 and 200000)?
