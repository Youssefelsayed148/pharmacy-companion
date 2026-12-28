# Install and operate (dedicated installation, one pharmacy)

Use with `docs/CONNECTOR_CHECKLIST.md` (before) and `docs/PILOT.md` (the pilot itself).

## Install
1. `cp .env.example .env` and replace every placeholder. Keep `COMPOSE_PROFILES` empty.
2. Write the mapping file for the real system in `mappings/`. Leave out a table or field the system does
   not have: what depends on it is switched off or shown as unknown.
3. `docker compose up -d --build --wait db backend frontend`
4. Preflight (SELECT only): `docker compose run --rm backend python -m app.sync check`
   It must report `ok: true`: every mapped column exists and the login cannot write.
5. Measure the load on the source, at a quiet time first:
   `docker compose run --rm backend python -m app.sync benchmark`
6. First owner: `docker compose run --rm -it backend python -m app.auth create-owner NAME`
7. Admin > Data source: watch the first sync. Admin > Features: switch off what is not wanted.

## Switching features
Owner: Admin > Features. Installer (cannot be overridden by the owner): `FEATURES_DISABLED=telegram,ai_assistant`.

## When something is wrong
| Symptom | Where to look | What to do |
|---|---|---|
| "Sync is failing" | Admin > Data source, recent runs | Run the check; confirm the source PC is on |
| "refusing to remove N of M rows" | same | Check the source table is intact before anything else |
| Reconciliation mismatch | the run's differences | Compare that day with the source system's own report |
| "data from source X" | backend log | A companion database serves one source; use a new one |

## Update
1. Put the new files in this folder (`git checkout VERSION`, or unpack them over the old ones). Keep `.env`.
2. Run `bash scripts/update.sh`, on Windows
   `powershell -ExecutionPolicy Bypass -File scripts\update.ps1`.

The script builds while the old version keeps running, then closes the dashboard, takes a backup, **restores that
backup into a throwaway database to prove it works**, migrates, starts the new version and checks it. The dashboard is
closed from the backup to the end. Do it outside opening hours.

- **"PHARMACY_TZ is not set"**: installations from before v2 Phase 4 do not have it. Add one line to `.env` with the
  zone the pharmacy system records its sales in, for example `PHARMACY_TZ=Africa/Cairo`, and run the script again.
  Nothing was changed. Until the line is there, every `docker compose` command with the new files stops with the same
  message; the running containers go on. Afterwards use Admin > Data source > Check the connection: it compares the clocks.
- **`MAPPING_PATH`** in `.env` is now obeyed (before, Docker always used the fake mapping). Check its value.
- **Encrypted backups** need the key to be verified: `--age-key FILE` (`-AgeKey FILE`). Without the key, only
  `--accept-unverified-backup` (`-AcceptUnverifiedBackup`) goes on.

## When an update fails, and going back later
| What happened | What the script does |
|---|---|
| Build, backup or verification failed | Nothing was changed; the old version runs |
| Migration failed | PostgreSQL undoes it; the old version starts again |
| New version does not start, database unchanged | The old version starts again |
| New version does not start, database changed | Asks you to type RESTORE. The backup becomes the live database; the replaced one is **kept** as `replaced_DATE` |
| Nobody answers, or no | Stops and prints the steps. The dashboard stays closed |

Go back after a successful update: `scripts/update.sh rollback` (`update.ps1 -Rollback`). If the database changed,
everything entered since the update is only in the kept `replaced_DATE` database. Afterwards put the old files back
in this folder too: the next `docker compose up --build` builds whatever is there.

**Telegram after a restore:** the restored database does not know what was sent after the backup. Reports and alerts of
that day (weekly and monthly ones up to 3 days back) can arrive a second time.

The script never deletes a volume, a backup or a database. Remove a `replaced_...` database by hand when the owner agrees.

## Recovery drill (before go-live, then every [number] months)
1. `docker compose run --rm backend python -m app.backup run`
2. `docker compose run --rm backend python -m app.backup verify /app/backups/FILE`
   (encrypted: add `-v /path/key.txt:/key.txt:ro` before `backend`, and `/key.txt` at the end). It restores into a
   throwaway database, compares it with the live one and removes it.
3. For a lost PC: install on another PC with a new, empty database, then restore the second copy into it (`docs/PILOT.md`).
4. Write down: date [ ], file [ ], minutes needed [ ], who [ ].

## Watching the installation
Admin > System shows one state per part. "Late" also covers jobs that silently stopped.
Limits: daily jobs 30 hours, rules 3 hours, a run without an end 1 hour, space for less than 10 backups (or 1 GB) is a
warning, less than 2 (or 256 MB) a failure. Nobody is called: somebody has to look.

## Plans and AI allowance (proposed packaging, not yet agreed)
Set by the installer in `.env`, then `docker compose up -d backend`. The split follows section 8 of the plan, which is
itself a proposal: confirm it before selling it.

| `PRODUCT_PLAN` | Included |
|---|---|
| empty | Everything (default; existing installations do not change) |
| `core` | Expiry, shortages, orders, dead stock, sales, reports, fixed assistant questions |
| `professional` | Everything: also overstock, price comparison, closing, credit, dues, tasks, Telegram and the AI assistant |

A module outside the plan is hidden and refused, its data stays and is back when the plan changes. Any other value
stops the backend with an error. `AI_MAX_DAILY_QUESTIONS` and `AI_MAX_DAILY_TOKENS` are ceilings per person per day
over the owner's own limits, `AI_MAX_MONTHLY_TOKENS` one per month for the whole pharmacy. There is no billing and no license check: this is a setting on the PC.

## Too many failed logins
5 wrong passwords for a name, or 30 from one address (`LOGIN_MAX_FAILS_PER_ADDRESS`), block it for 15 minutes.
Docker Desktop on Windows and tunnels may show every device under one address; then the second limit counts them together.
