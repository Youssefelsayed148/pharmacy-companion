"""What every source connector must provide. All methods are read-only.

An adapter never receives SQL from outside: table and column names come from the mapping file,
values are passed as parameters."""
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from app.mapping import Mapping, TableMapping


class SourceAdapter(Protocol):
    def describe(self, mapping: Mapping) -> list[str]:
        """Mapped tables or columns that the source does not have (empty = all present)."""

    def write_privileges(self, mapping: Mapping) -> list[str]:
        """Mapped tables this login could change. Must be empty."""

    def clock(self) -> datetime:
        """The source's own local time, without a zone, like the times in its tables."""

    def fetch_changed(self, table: str, tm: TableMapping, after: tuple[datetime, str] | None,
                      limit: int) -> list[dict]:
        """Rows changed after (modified, key), oldest first, at most `limit`."""

    def fetch_window(self, table: str, tm: TableMapping, since: datetime) -> list[dict]:
        """All rows dated on or after `since`."""

    def fetch_keys(self, tm: TableMapping) -> set[str]:
        """Every key in a table, to notice rows deleted in the source."""

    def daily_sales_totals(self, tm: TableMapping, since: datetime) -> dict[date, Decimal]:
        """Source total (quantity x unit price) per day."""

    def close(self) -> None: ...


def get_adapter(url: str, timeout_ms: int) -> SourceAdapter:
    """Pick the connector from the URL scheme. Only PostgreSQL exists; a new engine is added here when a
    customer needs it and read-only access is permitted."""
    scheme = url.split("://", 1)[0].split("+", 1)[0]
    if scheme in ("postgresql", "postgres"):
        from app.adapters.postgres import PostgresAdapter

        return PostgresAdapter(url, timeout_ms)
    raise ValueError(f"no connector for '{scheme}' sources (only PostgreSQL is supported)")
