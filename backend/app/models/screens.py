"""Tables added for the screens: KPI history, approved orders, report runs."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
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
    status: Mapped[str] = mapped_column(String(20))  # approved | cancelled | closed
    actor: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_id: Mapped[str | None] = mapped_column(String(64), unique=True)  # a repeated request finds this order
    purchases_seen: Mapped[int | None] = mapped_column(Integer)  # newest purchase_line id at approval
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # cancelled or closed
    purchases_end: Mapped[int | None] = mapped_column(Integer)  # newest purchase_line id when it ended


class OrderEvent(Base):
    """What happened to an approved order, and who did it."""

    __tablename__ = "order_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("order_draft.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(20))  # approved | exported | cancelled | closed
    detail: Mapped[dict | None] = mapped_column(JSONB)
    actor: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReportRun(Base):
    """Every report run is logged here. Failures are recorded, never swallowed."""

    __tablename__ = "report_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(10), server_default="daily")  # daily | week | month
    status: Mapped[str] = mapped_column(String(20))  # running | ok | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    path: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)


class NotificationLog(Base):
    """Every outbound notification (Telegram) is logged. Failures are recorded, never swallowed."""

    __tablename__ = "notification_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))  # telegram_daily | telegram_test
    status: Mapped[str] = mapped_column(String(20))  # ok | failed
    detail: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AssistantRun(Base):
    """Every free-text assistant question: what was asked, which read-only queries ran, what came back."""

    __tablename__ = "assistant_run"
    __table_args__ = (Index("ix_assistant_run_user_day", "username", "asked_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    tools_used: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20))  # ok | refused | failed | blocked (over a limit, no model call)
    error: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(60))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    username: Mapped[str | None] = mapped_column(String(60))  # who asked (caps are per user per day)
    unverified: Mapped[list | None] = mapped_column(JSONB)  # numbers in the answer that came from no tool result
