"""Read-only adapter for a PostgreSQL legacy database.

Only SELECT queries run here. The connection is read-only at the session level, has a
statement timeout, and the login itself is read-only. Legacy names come from the mapping.
"""
from datetime import date, datetime
from decimal import Decimal

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.mapping import DATE_FIELD, STANDARD_FIELDS, Mapping, TableMapping

# Reference columns and identifiers are read as text: legacy keys may be numbers or strings.
_TEXT_FIELDS = {"invoice_no", "purchase_no", "barcode"}


def _as_text(field: str) -> bool:
    return field.endswith("_source_id") or field in _TEXT_FIELDS


class PostgresAdapter:
    def __init__(self, url: str, timeout_ms: int = 5000):
        self._url = url
        self._timeout_ms = timeout_ms
        self._conn: psycopg.Connection | None = None

    def _connection(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            conn = psycopg.connect(
                self._url,
                row_factory=dict_row,
                options=f"-c statement_timeout={int(self._timeout_ms)}",
            )
            conn.read_only = True
            self._conn = conn
        return self._conn

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()
        self._conn = None

    def _select(self, query: sql.Composable, params: tuple = ()) -> list[dict]:
        conn = self._connection()
        try:
            with conn.cursor() as cur:
                cur.execute(query, params)
                return cur.fetchall()
        except Exception:
            self.close()  # drop a possibly broken connection; the next call reconnects
            raise
        finally:
            if self._conn is not None and not self._conn.closed:
                self._conn.rollback()  # end the read-only transaction

    @staticmethod
    def _select_list(table: str, tm: TableMapping) -> sql.Composable:
        parts = [
            sql.SQL("CAST({} AS TEXT) AS source_id").format(sql.Identifier(tm.key)),
            sql.SQL("{} AS _modified").format(sql.Identifier(tm.modified)),
        ]
        for field, column in tm.columns.items():
            ident = sql.Identifier(column)
            if _as_text(field):
                parts.append(sql.SQL("CAST({} AS TEXT) AS {}").format(ident, sql.Identifier(field)))
            else:
                parts.append(sql.SQL("{} AS {}").format(ident, sql.Identifier(field)))
        for field in STANDARD_FIELDS[table]:
            if field not in tm.columns:  # not available in this source: stored as unknown (NULL), never 0
                parts.append(sql.SQL("NULL AS {}").format(sql.Identifier(field)))
        return sql.SQL(", ").join(parts)

    def describe(self, mapping: Mapping) -> list[str]:
        rows = self._select(sql.SQL(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema()"))
        have: dict[str, set[str]] = {}
        for r in rows:
            have.setdefault(r["table_name"], set()).add(r["column_name"])
        missing = []
        for tm in mapping.tables.values():
            if tm.source not in have:
                missing.append(tm.source)
                continue
            for column in (tm.key, tm.modified, *tm.columns.values()):
                if column not in have[tm.source]:
                    missing.append(f"{tm.source}.{column}")
        return missing

    def write_privileges(self, mapping: Mapping) -> list[str]:
        query = sql.SQL("SELECT has_table_privilege(current_user, %s::regclass, 'INSERT,UPDATE,DELETE,TRUNCATE') AS w")
        return [tm.source for tm in mapping.tables.values()
                if self._select(query, (sql.Identifier(tm.source).as_string(self._connection()),))[0]["w"]]

    def clock(self) -> datetime:
        return self._select(sql.SQL("SELECT LOCALTIMESTAMP AS t"))[0]["t"]

    def fetch_keys(self, tm: TableMapping) -> set[str]:
        query = sql.SQL("SELECT CAST({} AS TEXT) AS k FROM {}").format(
            sql.Identifier(tm.key), sql.Identifier(tm.source))
        return {r["k"] for r in self._select(query)}

    def fetch_changed(
        self, table: str, tm: TableMapping, after: tuple[datetime, str] | None, limit: int
    ) -> list[dict]:
        """Rows changed after (modified, key), oldest first, at most `limit`."""
        key_text = sql.SQL("CAST({} AS TEXT)").format(sql.Identifier(tm.key))
        mod = sql.Identifier(tm.modified)
        where = sql.SQL("")
        params: tuple = ()
        if after is not None:
            where = sql.SQL(" WHERE ({}, {}) > (%s, %s)").format(mod, key_text)
            params = (after[0], after[1])
        query = sql.SQL("SELECT {} FROM {}{} ORDER BY {}, {} LIMIT %s").format(
            self._select_list(table, tm), sql.Identifier(tm.source), where, mod, key_text
        )
        return self._select(query, params + (limit,))

    def fetch_window(self, table: str, tm: TableMapping, since: datetime) -> list[dict]:
        """All rows whose date column is on or after `since` (used by reconciliation)."""
        date_col = sql.Identifier(tm.columns[DATE_FIELD[table]])
        query = sql.SQL("SELECT {} FROM {} WHERE {} >= %s ORDER BY {}").format(
            self._select_list(table, tm), sql.Identifier(tm.source), date_col, sql.Identifier(tm.key)
        )
        return self._select(query, (since,))

    def daily_sales_totals(self, tm: TableMapping, since: datetime) -> dict[date, Decimal]:
        """Source total (quantity x unit price) per day, from `since` on."""
        sold = sql.Identifier(tm.columns["sold_at"])
        query = sql.SQL(
            "SELECT CAST({sold} AS DATE) AS day, SUM({qty} * {price}) AS total "
            "FROM {src} WHERE {sold} >= %s GROUP BY 1"
        ).format(
            sold=sold,
            qty=sql.Identifier(tm.columns["quantity"]),
            price=sql.Identifier(tm.columns["unit_price"]),
            src=sql.Identifier(tm.source),
        )
        return {r["day"]: Decimal(r["total"]) for r in self._select(query, (since,))}
