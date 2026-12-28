"""Phase 5 tables: tasks, assistant drafts and outgoing messages."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Task(Base):
    """Something staff should do. Changes nothing outside the companion."""

    __tablename__ = "task"
    __table_args__ = (CheckConstraint("status in ('open','done','cancelled')", name="ck_task_status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    assignee: Mapped[str | None] = mapped_column(String(60))  # username
    due_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), index=True)
    source: Mapped[str] = mapped_column(String(12))  # manual | template | assistant
    template: Mapped[str | None] = mapped_column(String(40))
    data: Mapped[dict | None] = mapped_column(JSONB)  # figures behind a template task, for its text on screen
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    created_by: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_by: Mapped[str | None] = mapped_column(String(60))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AssistantDraft(Base):
    """What the assistant prepared. It has no effect until the person who asked confirms exactly this content."""

    __tablename__ = "assistant_draft"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # task | order
    content: Mapped[dict] = mapped_column(JSONB)
    unverified: Mapped[list | None] = mapped_column(JSONB)  # numbers that came from no tool result
    status: Mapped[str] = mapped_column(String(12), index=True)  # draft | confirmed | dismissed
    created_by: Mapped[str] = mapped_column(String(60), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutboundMessage(Base):
    """One scheduled Telegram message. One row per key and day, so it is never queued twice."""

    __tablename__ = "outbound_message"
    __table_args__ = (UniqueConstraint("key", "day", name="uq_outbound_key_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(40))  # daily | weekly | monthly | alert:<condition>
    day: Mapped[date] = mapped_column(Date)  # the day (or last day) the message is about
    # pending | sending | sent | failed | unknown (it may have arrived, so it is not sent again) | skipped
    status: Mapped[str] = mapped_column(String(10), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    parts_done: Mapped[int] = mapped_column(Integer, default=0)  # a message can be text plus a file
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
