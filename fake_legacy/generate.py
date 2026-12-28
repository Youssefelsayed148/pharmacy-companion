"""Generate and tweak the FAKE legacy pharmacy database.

Fake data only. Every write goes through assert_fake(), which refuses any
database whose name does not start with "fake_legacy".

CLI (admin URL in env LEGACY_ADMIN_URL, read-only role password in LEGACY_RO_PASSWORD):
    python generate.py generate       # (re)build schema and data
    python generate.py late-changes   # edit, delete and return inside the last 7 days
    python generate.py simulate       # insert a few new sales at "now"
"""
import argparse
import os
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import psycopg
from psycopg import sql

SCHEMA = Path(__file__).with_name("schema.sql")
MASTER_LASTMOD = datetime(2020, 1, 1, 6, 0, 0)

NAMES = [
    "Paracetamol 500mg Tab", "Ibuprofen 400mg Tab", "Amoxicillin 500mg Cap", "Cetirizine 10mg Tab",
    "Omeprazole 20mg Cap", "Metformin 500mg Tab", "Amlodipine 5mg Tab", "Atorvastatin 20mg Tab",
    "Loratadine 10mg Tab", "Diclofenac 50mg Tab", "Azithromycin 250mg Tab", "Salbutamol Inhaler",
    "Vitamin C 1000mg Eff", "Oral Rehydration Salts", "Cough Syrup 100ml", "Antacid Chewable Tab",
    "Hydrocortisone 1% Cream", "Povidone Iodine 10% Sol", "Saline Nasal Spray", "Eye Drops Lubricant",
    "Multivitamin Tab", "Zinc 20mg Tab", "Folic Acid 5mg Tab", "Aspirin 75mg Tab",
    "Ranitidine-Free Antacid Susp", "Lactulose Syrup 200ml", "Mebeverine 135mg Tab", "Domperidone 10mg Tab",
    "Clotrimazole 1% Cream", "Calamine Lotion 100ml",
]
PACKS = ["x10", "x20", "x30", "x50", "x100", "x12", "x24", "x60", "x90", "x14"]


def assert_fake(conn):
    name = conn.info.dbname
    if not name.startswith("fake_legacy"):
        raise SystemExit(
            f"Refusing to write to database '{name}': only databases named fake_legacy* are allowed."
        )


def _connect(url):
    conn = psycopg.connect(url)
    try:
        assert_fake(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def generate(admin_url, ro_password, seed=42, today=None, n_items=300, n_suppliers=10, days=120):
    today = today or date.today()
    rnd = random.Random(seed)
    cap = datetime.now() - timedelta(minutes=5)

    def capped(ts):
        return cap - timedelta(seconds=rnd.randint(0, 3600)) if ts > cap else ts

    suppliers = [(i, f"Fake Supplier {i:02d}", MASTER_LASTMOD) for i in range(1, n_suppliers + 1)]
    items, batches, stock, purchases = [], [], [], []
    batch_id = 0
    pline = 0
    for code in range(1, n_items + 1):
        name = f"{NAMES[(code - 1) % len(NAMES)]} {PACKS[((code - 1) // len(NAMES)) % len(PACKS)]}"
        price = round(rnd.uniform(2, 150), 2)
        cost = round(price * rnd.uniform(0.6, 0.8), 2)
        items.append((code, name, rnd.randint(1, n_suppliers), rnd.randint(5, 30), price, f"290{code:010d}", MASTER_LASTMOD))
        total_qty = 0
        for _ in range(rnd.randint(1, 3)):
            batch_id += 1
            qty = rnd.randint(0, 80)
            total_qty += qty
            bcost = round(cost * rnd.uniform(0.95, 1.05), 2)
            expiry = today + timedelta(days=rnd.randint(-30, 400))
            batches.append((batch_id, code, f"B{rnd.randint(10000, 99999)}", expiry, qty, bcost, MASTER_LASTMOD))
            pline += 1
            pdate = datetime.combine(today - timedelta(days=rnd.randint(10, days)), time(10, 0))
            purchases.append((pline, 1000 + batch_id // 5, code, batch_id, items[-1][2],
                              qty + rnd.randint(0, 50), bcost, pdate, MASTER_LASTMOD))
        stock.append((code, total_qty, MASTER_LASTMOD))

    by_item = {}
    for b in batches:
        by_item.setdefault(b[1], []).append(b[0])
    sales, inv, line = [], 0, 0
    for d in range(days):
        day = today - timedelta(days=days - 1 - d)
        for _ in range(rnd.randint(10, 25)):
            inv += 1
            sold = capped(datetime.combine(day, time(rnd.randint(8, 20), rnd.randint(0, 59), rnd.randint(0, 59))))
            for _ in range(rnd.randint(1, 4)):
                line += 1
                it = rnd.choice(items)
                sales.append((line, inv, it[0], rnd.choice(by_item[it[0]]), rnd.randint(1, 3),
                              it[4], sold, sold + timedelta(seconds=30)))

    with _connect(admin_url) as conn:
        conn.execute(SCHEMA.read_text())
        with conn.cursor() as cur:
            cur.executemany('INSERT INTO "tbl_Suppliers" VALUES (%s,%s,%s)', suppliers)
            cur.executemany('INSERT INTO "tbl_Items" VALUES (%s,%s,%s,%s,%s,%s,%s)', items)
            cur.executemany('INSERT INTO "tbl_Batches" VALUES (%s,%s,%s,%s,%s,%s,%s)', batches)
            cur.executemany('INSERT INTO "tbl_Stock" VALUES (%s,%s,%s)', stock)
            cur.executemany('INSERT INTO "tbl_SalesLines" VALUES (%s,%s,%s,%s,%s,%s,%s,%s)', sales)
            cur.executemany('INSERT INTO "tbl_PurchLines" VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)', purchases)
            exists = cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'legacy_ro'").fetchone()
            verb = "ALTER" if exists else "CREATE"
            cur.execute(sql.SQL("{} ROLE legacy_ro LOGIN PASSWORD {}").format(sql.SQL(verb), sql.Literal(ro_password)))
            cur.execute("ALTER ROLE legacy_ro SET default_transaction_read_only = on")
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO legacy_ro").format(sql.Identifier(conn.info.dbname)))
            cur.execute("GRANT USAGE ON SCHEMA public TO legacy_ro")
            cur.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO legacy_ro")
    return {"suppliers": len(suppliers), "items": len(items), "batches": len(batches),
            "sales_lines": len(sales), "purchase_lines": len(purchases)}


def apply_late_changes(admin_url, today=None):
    today = today or date.today()
    out = {}
    with _connect(admin_url) as conn:
        cur = conn.cursor()
        d3, d2, d1 = today - timedelta(days=3), today - timedelta(days=2), today - timedelta(days=1)
        # (a) edit without touching LastMod (only reconciliation can see it)
        r = cur.execute('SELECT min("LineID") FROM "tbl_SalesLines" WHERE "SaleDt"::date = %s', (d3,)).fetchone()[0]
        if r is not None:
            cur.execute('UPDATE "tbl_SalesLines" SET "Qty" = "Qty" + 2 WHERE "LineID" = %s', (r,))
        out["edited_line_id"] = r
        # (b) hard delete of a whole invoice
        inv = cur.execute('SELECT min("InvNo") FROM "tbl_SalesLines" WHERE "SaleDt"::date = %s', (d2,)).fetchone()[0]
        deleted = []
        if inv is not None:
            deleted = [x[0] for x in cur.execute('DELETE FROM "tbl_SalesLines" WHERE "InvNo" = %s RETURNING "LineID"', (inv,)).fetchall()]
        out["deleted_invoice"] = inv
        out["deleted_line_ids"] = deleted
        # (c) return: new negative line with a fresh LastMod
        src = cur.execute('SELECT "LineID","ItemCode","BatchID","UnitPrc" FROM "tbl_SalesLines" '
                          'WHERE "SaleDt"::date = %s ORDER BY "LineID" LIMIT 1', (d1,)).fetchone()
        ret = None
        if src:
            new_line = cur.execute('SELECT max("LineID") + 1 FROM "tbl_SalesLines"').fetchone()[0]
            new_inv = cur.execute('SELECT max("InvNo") + 1 FROM "tbl_SalesLines"').fetchone()[0]
            sold = datetime.combine(d1, time(21, 0))
            cur.execute('INSERT INTO "tbl_SalesLines" VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                        (new_line, new_inv, src[1], src[2], -1, src[3], sold, datetime.now()))
            ret = new_line
        out["return_line_id"] = ret
    return out


def simulate_sales(admin_url, n=5):
    with _connect(admin_url) as conn:
        cur = conn.cursor()
        line = cur.execute('SELECT coalesce(max("LineID"),0) FROM "tbl_SalesLines"').fetchone()[0]
        inv = cur.execute('SELECT coalesce(max("InvNo"),0) + 1 FROM "tbl_SalesLines"').fetchone()[0]
        items = cur.execute('SELECT "ItemCode","SellPrc" FROM "tbl_Items" ORDER BY random() LIMIT %s', (n,)).fetchall()
        now = datetime.now()
        for i, (code, price) in enumerate(items, 1):
            cur.execute('INSERT INTO "tbl_SalesLines" VALUES (%s,%s,%s,NULL,%s,%s,%s,%s)',
                        (line + i, inv, code, 1, price, now, now))
    return {"invoice": inv, "lines": len(items)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["generate", "late-changes", "simulate"])
    a = p.parse_args(argv)
    url = os.environ.get("LEGACY_ADMIN_URL")
    if not url:
        sys.exit("LEGACY_ADMIN_URL is not set")
    if a.command == "generate":
        pw = os.environ.get("LEGACY_RO_PASSWORD")
        if not pw:
            sys.exit("LEGACY_RO_PASSWORD is not set")
        print(generate(url, pw))
    elif a.command == "late-changes":
        print(apply_late_changes(url))
    else:
        print(simulate_sales(url))


if __name__ == "__main__":
    main()
