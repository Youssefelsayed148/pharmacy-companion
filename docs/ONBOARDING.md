# Onboarding: short checklist

Details: `docs/CONNECTOR_CHECKLIST.md` (access), `docs/RUNBOOK.md` (install), `docs/PILOT.md` (first day).
Write no passwords and no pharmacy figures in this file.

## Installer
- [ ] Written permission, license terms checked, engine in `docs/SUPPORTED_CONNECTORS.md`.
- [ ] A separate read-only login exists.
- [ ] `.env` filled in: every placeholder replaced, `COMPOSE_PROFILES` empty, `MAPPING_PATH` set.
- [ ] `PHARMACY_TZ` set to the zone the pharmacy system records its sales in, for example `Africa/Cairo`. It is
      required: without it nothing starts. With a wrong zone, sales land in the wrong day or shift.
- [ ] `PRODUCT_PLAN`, `AI_MAX_DAILY_QUESTIONS`, `AI_MAX_DAILY_TOKENS` and `AI_MAX_MONTHLY_TOKENS` as agreed (empty or 0 = no limit).
- [ ] Admin > Data source > Check the connection is green: all columns found, the login cannot write, and the two
      clocks differ by less than 5 minutes.
- [ ] Admin > System: every part is "Working" or deliberately "Off" the morning after the first night.
- [ ] Backup key, if used, is stored away from this PC; one restore was tried.
- [ ] The PC stays on at night (backup 03:00, comparison 02:00) and its disk is encrypted.

## Owner
- [ ] Own login, own password. One account per person, no shared accounts.
- [ ] Roles understood: cashier, pharmacist, owner (`docs/API.md`, Phase 6).
- [ ] Features not wanted are switched off (Admin > Features).
- [ ] Log periods decided, or left empty to keep everything (Admin > System).
- [ ] Knows the two banners: "No connection to the companion" and "Sync is failing".
- [ ] Scorecard baseline agreed (`docs/PILOT.md`).

## Somebody leaves, or a device is lost
1. Admin > Users > Disable. It works at once, on every device: open screens get no new data.
2. Lost device: reset that person's password, or use "Sign out everyone".
3. Remove them from the Telegram chat: the companion cannot do that. Give their open tasks to somebody else (Tasks).
   Their undecided assistant drafts stay in the database; nobody else can open them.
4. They knew a shared secret (Wi-Fi, remote access, backup key): change it.

## End of the contract
- [ ] The owner or vendor removes the read-only database login. **Do this first**: it ends all reading.
- [ ] Agree in writing what happens to the companion's data: handed over, kept until [date], or destroyed.
- [ ] Last backup handed to the owner, with proof that it can be restored.
- [ ] Remove remote access (Tailscale, tunnel), the Telegram bot token and the AI key.
- [ ] All companion users disabled, installer accounts first.
- [ ] Only after the owner's written approval: `docker compose down -v` (this deletes the data and the backups in
      Docker), the second backup copy, and `.env`.
- [ ] Date and names: [ ]
