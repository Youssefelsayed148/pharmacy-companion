# Read-only access and discovery checklist

Fill this in before writing any adapter for a real system. Keep answers, not data: no patient,
customer or sales rows, and no passwords, in this file or in Git.

## Permission
- [ ] Owner's written permission to read the database. Date and name: [ ]
- [ ] Vendor license terms checked; vendor permission obtained where the terms require it: [ ]
- [ ] Agreement on what leaves the pharmacy (nothing by default) and how long copies are kept: [ ]

## System
- [ ] Vendor and product name, version: [ ]
- [ ] Database engine and version (run `scripts/discovery.ps1`): [ ]
- [ ] Where it runs (server PC name, Windows version): [ ]
- [ ] Access route: direct read-only login, supported read API, or approved file export: [ ]

## Read-only login
- [ ] A separate login for the companion, created by the owner or vendor.
- [ ] SELECT only, on the needed tables only. No write, DDL, trigger or settings rights.
- [ ] Proven: an UPDATE attempt with this login is refused (try it on a test copy, not live data).
- [ ] Connection limit and query timeout agreed: [ ]

## Data needed (mark each: available, unreliable, missing)
| Data | Needed for | Status |
|---|---|---|
| Items, supplier per item, minimum level, selling price | shortages, orders | [ ] |
| Batches with expiry date and quantity | expiry | [ ] |
| Purchase cost per batch or per purchase line | value at risk, order totals | [ ] |
| Stock on hand per item | shortages, stock | [ ] |
| Sale lines with date, quantity, price; how returns appear | sales, forecasts | [ ] |
| Purchase lines | order matching, supplier dues | [ ] |
| A reliable "last modified" column per table | incremental sync | [ ] |
| How deletions appear | reconciliation | [ ] |
| Discounts, payment method, branch | finance, multi-branch | [ ] |

## Acceptance on real data
- [ ] One past day's synced sales total equals the system's own report.
- [ ] Five batches checked against the shelf. Five items' stock checked against the shelf.
- [ ] Sync impact on the server measured while the pharmacy is working.
