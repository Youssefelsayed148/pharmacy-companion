# fake_legacy

A generated FAKE pharmacy database for development and tests. No real patient, customer or financial data, ever.
It imitates a messy legacy system: mixed-case names such as `"tbl_Items"."ItemNm"`, hard deletes, edits that do not update `LastMod`.

- `schema.sql`: the six legacy tables (suppliers, items, batches, stock, sales lines, purchase lines). No customer tables.
- `generate.py`: builds the data (fixed seed, so it is repeatable) and creates the `legacy_ro` login (SELECT only, read-only transactions).
- Safety: the scripts refuse to write to any database whose name does not start with `fake_legacy`.

## Run
Set `LEGACY_ADMIN_URL` (admin login of the fake database) and `LEGACY_RO_PASSWORD`, then:
```bash
python fake_legacy/generate.py generate       # rebuild schema and data (drops the fake tables first)
python fake_legacy/generate.py late-changes   # edit, delete and return inside the last 7 days
python fake_legacy/generate.py simulate       # add a few new sales "now" to watch the sync pick them up
```
Stock quantities are generated, not derived from the generated sales.
