# Supported connectors

What the companion can read today. "Tested" says where; nothing here has read a real pharmacy system yet.

| Source | Status | Tested on | Notes |
|---|---|---|---|
| PostgreSQL | Built | The generated fake pharmacy database only (PostgreSQL 16) | Read-only transactions, query timeout, paged reads |
| SQL Server | Not built | - | Needs a real customer, permission and a read-only login first |
| MySQL / MariaDB | Not built | - | Same |
| Firebird | Not built | - | Same |
| Vendor API | Not built | - | Same, plus the vendor's written permission |
| File export (CSV, Excel) | Not built | - | Same, plus an agreed export schedule |

**No named pharmacy product or version is supported yet.** A product is added below only after
`docs/CONNECTOR_CHECKLIST.md` is complete for it, including the acceptance on real data.

| Product and version | Engine | Mapping file | Accepted by, date | Limits |
|---|---|---|---|---|
| [none yet] | | | | |

## What each kind of data switches on
A missing table or field switches off what depends on it, or shows "unknown". It is never counted as zero.

| Data in the source | Needed for |
|---|---|
| Batches with expiry date | Expiry; with sales also dead stock and overstock |
| Minimum quantity per item | Shortages and order suggestions |
| Sale lines | Sales figures, reports, shift closing, selling pace |
| Purchase lines | Price comparison, matching orders with deliveries |
| Cost per batch or purchase | Amounts at risk, order totals, margin |

What a source must offer: a login that can only read, a stable key per row, and a reliable "last modified" time per
table. Deleted rows are noticed at the nightly comparison. One source per companion database.
