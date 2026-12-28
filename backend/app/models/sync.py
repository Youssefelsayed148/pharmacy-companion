from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class MappingVersion(Base):
    """One row each time a different mapping file content is loaded."""

    __tablename__ = "mapping_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SyncCursor(Base):
    """Last row seen per standard table: (last_modified, last_key) from the legacy system."""

    __tablename__ = "sync_cursor"

    source_key: Mapped[str] = mapped_column(String(40), primary_key=True, default="main")

    table_name: Mapped[str] = mapped_column(String(50), primary_key=True)
    last_modified: Mapped[datetime] = mapped_column(DateTime)
    last_key: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SyncRun(Base):
    """One row per sync or reconciliation run. Failures are recorded, never swallowed."""

    __tablename__ = "sync_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_key: Mapped[str] = mapped_column(String(40), server_default="main")
    mapping_hash: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20), index=True)  # delta | reconcile
    status: Mapped[str] = mapped_column(String(20))  # running | ok | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[dict | None] = mapped_column(JSONB)
