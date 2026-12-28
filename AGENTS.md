# AGENTS.md: rules for coding agents

Read `docs/SPEC.md` for what we build and `STATE.md` for where we are. Update `STATE.md` at the end of every session.

## Stack
Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (companion database), APScheduler, React for the dashboard. Prefer official, widely used libraries over community clones.

## Hard rules
1. **Never write to the legacy database.** Its connection uses a read-only login. Code that touches it only runs SELECT queries, with a timeout.
2. **No triggers, no schema changes, no settings changes** on the legacy database.
3. **No real patient, customer or financial data in the repo, tests or logs.** Development uses a generated fake legacy database.
4. **Secrets live in environment files**, which are git-ignored. Provide a `.env.example` with placeholders.
5. **Do not decompile, patch or bypass licensing** of any third-party program.
6. **Plan first.** Before changing code, configs or the database schema, state the plan and the exact changes, then wait for approval. After approval, carry it out without re-asking at each step.
7. **Reversible by default:** use Git branches, Alembic migrations with downgrades, and back up before changing configuration. Move files to a backup folder instead of deleting, unless told to delete.
8. **Never invent results or numbers** in reports, docs or messages. Use placeholders such as `[amount]` for unknowns.

## Repo layout
```
backend/
  app/
    adapters/      # one per legacy engine (read-only)
    mapping/       # YAML mapping loader and validator
    sync/          # polling, delta pull, nightly reconciliation
    rules/         # expiry, shortage, dead stock
    api/           # FastAPI routes, live updates
    reports/       # daily PDF
    models/        # companion database models
  migrations/
  tests/
frontend/
  src/
    components/    # KPI card, insight card, tabs, drawer, palette, charts
    screens/       # Home, Expiry, Orders, Stock, Report
    theme/         # CSS variables for light and dark
    strings/       # all UI text, English first
  public/          # PWA manifest and icons
fake_legacy/       # generated fake pharmacy database for development
mappings/          # per-pharmacy YAML mapping files (no secrets)
docs/              # SPEC.md (STATE.md and AGENTS.md live in the repo root)
```

## Coding conventions
- Standard model names are English, snake_case. Legacy names appear only in the mapping files and adapters.
- Every sync and report run is logged to its table. Failures are never swallowed silently.
- Sync operations are idempotent: running one twice gives the same result.
- Keep UI text in one place (a strings file) so Arabic can be added later.

## Frontend conventions
- The reference design is the prototype linked in `SPEC.md` section 8. Match its look and behavior. It uses sample data and must never be mistaken for real figures.
- Colors, shadows and spacing come from the theme CSS variables. No hard-coded colors in components.
- Every alert or insight shows what is wrong, why, and at least one action.
- Real `<button>`, `<a>` and labeled `<input>` elements. Keyboard support for Ctrl+K and Esc. Visible focus.
- Animate live updates, and honor `prefers-reduced-motion`.
- UI text only through the strings file. Use logical CSS properties (`margin-inline`, `padding-inline`) so right-to-left can be added.
- Desktop first, fluid layout, and a phone layout with a bottom tab bar.
- The fixed assistant questions are answered from backend queries and work offline. Free-text questions may call a language model only when AI is switched on (off by default), through fixed read-only tools. Backend code does the arithmetic.

## Testing
Test only what is worth testing:
- Money logic: value at risk, expiry windows, reorder quantities, dead-stock cut-off.
- Reconciliation: the synced sales total equals the source total for a test day.
Do not mock the code under test, and do not chase coverage numbers.

## Definition of done for any task
It runs, the relevant tests pass, `STATE.md` is updated, and nothing writes to the legacy database.
