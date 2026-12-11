"""Read-only adapter for a PostgreSQL legacy database.

Only SELECT queries run here. The connection is read-only at the session level, has a
statement timeout, and the login itself is read-only. Legacy names come from the mapping.
"""
from datetime import date, datetime
from decimal import Decimal

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.mapping import DATE_FIELD, TableMapping

# Reference columns and identifiers are read as text: legacy keys may be numbers or strings.
_TEXT_FIELDS = {"invoice_no", "purchase_no"}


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
    def _select_list(tm: TableMapping) -> sql.Composable:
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
        return sql.SQL(", ").join(parts)

    def fetch_changed(
        self, tm: TableMapping, after: tuple[datetime, str] | None, limit: int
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
            self._select_list(tm), sql.Identifier(tm.source), where, mod, key_text
        )
        return self._select(query, params + (limit,))

    def fetch_window(self, table: str, tm: TableMapping, since: datetime) -> list[dict]:
        """All rows whose date column is on or after `since` (used by reconciliation)."""
        date_col = sql.Identifier(tm.columns[DATE_FIELD[table]])
        query = sql.SQL("SELECT {} FROM {} WHERE {} >= %s ORDER BY {}").format(
            self._select_list(tm), sql.Identifier(tm.source), date_col, sql.Identifier(tm.key)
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
