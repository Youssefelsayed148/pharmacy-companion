# Pilot checklist

Nothing here has been run on a real pharmacy PC. Items marked [placeholder] are for the owner to decide. Never put real passwords or tokens in this file or in Git.

## Before the visit
- [ ] Written permission from the owner to connect, and the vendor's license terms checked (see `docs/SPEC.md` section 9).
- [ ] Run the discovery script on a normal PC first (STATE.md: still untested).
- [ ] A read-only database login exists for the companion. It must not be able to write (the companion only ever runs SELECT with a timeout).
- [ ] Decide with the owner: lead time and cover days [placeholders 3 and 14], dead-stock window [placeholder 90], currency, daily target, owner and pharmacy names, report hour, how many backup copies to keep [placeholder 14].

## Install on the pharmacy PC (Docker Compose)
1. Install Docker, then copy this repo. `cp .env.example .env` and replace EVERY placeholder (database passwords, `LEGACY_DB_URL`, `MAPPING_PATH`). `.env` is git-ignored.
2. Write the mapping file for the real database in `mappings/` (only the adapter and mapping change; see README).
3. `docker compose up --build -d db backend frontend` (not `legacy_db` or `fake_legacy_tools`: those are for the fake development database only).
4. Create the first owner: `docker compose run --rm -it backend python -m app.auth create-owner OWNER_NAME`. There is no default password. Then add the pharmacist and cashier accounts in Admin > Users.
5. Open `http://PC-NAME:8080` from another computer on the pharmacy network. Keep `AUTH_REQUIRED=true`.
6. Optional: set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, and `AI_ENABLED` with `ANTHROPIC_API_KEY` (only after the owner agrees that figures may be sent to the model service).
7. Turn on disk encryption for the PC (for example BitLocker): backups and the database live on that disk.

## Phone access
Use a private network (Tailscale) or a Cloudflare Tunnel. Never open router ports. If the tunnel serves https, set `COOKIE_SECURE=true`. The PC must be on.

## Day-one test script
- [ ] Pick one past day. The synced sales total equals the legacy system's own report for that day (reconciliation). Write the two numbers in the report, not here.
- [ ] Expiry list: check five batches against the shelf. Shortage list: check five items against what the staff would reorder.
- [ ] Log in as cashier: only Home, Expiry, Stock and Closing are visible. Log in as pharmacist: no Admin, no void buttons.
- [ ] Open a shift as the cashier, make a test count at close, and confirm the difference matches a hand calculation.
- [ ] Unplug the network cable of the pharmacy PC: the screen shows the sync failure banner with what to do. Plug it back: it recovers.
- [ ] Admin > Backups > Back up now: the run shows ok.

## Backups and restore
- A backup runs every night at 03:00 and keeps the newest copies (`BACKUP_KEEP_COUNT`). Files are in the `backups` Docker volume (`/app/backups` inside the backend container). A failed or late backup shows as a banner and in Admin > Backups.
- Second copy: set `BACKUP_COPY_HOST_DIR` in `.env` to a USB drive or network share path, then `docker compose up -d`. Every good backup is copied there and the same number is kept. If the drive is missing or full the backup itself still succeeds, but the screen shows a "second copy failed" warning. Cloud upload is not built.
- Encryption: make a key pair on ANOTHER computer with `age-keygen -o owner-key.txt`. Put only the public line (`age1...`) in `.env` as `BACKUP_AGE_RECIPIENT`. Print or store `owner-key.txt` offline. Backups then end in `.dump.age`. **Lose the key file and the encrypted backups cannot be opened.** Test a restore with the key before relying on it.
- Restore into a NEW, EMPTY database, never over the live one (the tool refuses):
  ```bash
  docker compose exec db psql -U companion -d postgres -c "create database restore_check"
  docker compose run --rm backend python -m app.backup restore /app/backups/FILE.dump \
    postgresql://USER:PASSWORD@db:5432/restore_check
  ```
  For an encrypted file (`.dump.age`) add the key file as a last argument, mounted into the container for the restore only (for example `-v /path/owner-key.txt:/key.txt:ro` and `/key.txt` at the end of the command).
  Do a restore test once during the pilot and write down the date.
- Agree in writing how long the data is kept [placeholder].

## Checking Docker itself
`scripts/verify_compose.sh` starts the stack with FAKE data and checks the main parts. It was run once on a development PC (2026-12-17) and passed: start, login required, nginx proxy, backup, restore. It uses the `dev` bootstrap, which a real install does not enable. Run it again on the pharmacy PC before the visit, with FAKE data only.

## Pilot scorecard (template)
Agree the baseline, period and goals with the owner **before** recommendations are used. Fill in only measured values;
write "not measured" instead of a guess. Note season, holidays and other changes next to the result.

Pharmacy: [name]. Baseline: [from] to [to]. Pilot: [from] to [to].

| Outcome | How it is measured | Baseline | Pilot | Goal agreed |
|---|---|---|---|---|
| Less expiry loss | Cost of stock really written off or returned (not the estimate) | [amount] | [amount] | [amount] |
| Better availability | Days out of stock for [number] agreed products | [days] | [days] | [days] |
| Less capital tied up | Stock value, and value of dead stock, same day of month | [amount] | [amount] | [amount] |
| Faster purchasing | Minutes to prepare one order | [minutes] | [minutes] | [minutes] |
| Financial visibility | Minutes for the daily report and to explain a cash difference | [minutes] | [minutes] | [minutes] |
| Useful AI (if on) | Correct answers out of [number] agreed real questions; cost | [n/a] | [number], [amount] | [number] |
| Integration | Days the comparison matched; longest delay; load on the server | [n/a] | [days], [minutes], [ms] | [days] |
| Adoption | Days the owner opened it; alerts closed with an outcome | [n/a] | [days], [number] | [days] |

Critical defects open: [number]. Owner's decision: [accept / continue / stop]. Name, date: [ ]
