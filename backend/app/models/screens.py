"""Tables added for the screens: KPI history, approved orders, report runs."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class KpiSnapshot(Base):
    """One value per KPI per day (overwritten by each rules run that day). Feeds the sparklines."""

    __tablename__ = "kpi_snapshot"
    __table_args__ = (UniqueConstraint("day", "key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    key: Mapped[str] = mapped_column(String(50))
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class OrderDraft(Base):
    """An order the staff approved (also the log of approvals and exports). Nothing is sent to suppliers."""

    __tablename__ = "order_draft"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_source_id: Mapped[str | None] = mapped_column(String(64))
    lines: Mapped[list] = mapped_column(JSONB)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(20))  # draft | approved
    actor: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReportRun(Base):
    """Every report run is logged here. Failures are recorded, never swallowed."""

    __tablename__ = "report_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20))  # running | ok | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    path: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
