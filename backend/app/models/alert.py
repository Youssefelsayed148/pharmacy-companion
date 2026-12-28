from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Alert(Base):
    """One alert per stable key (expiry:<batch>, shortage:<item>, dead_stock:<item>).

    status: open (needs action), handled (staff marked done, condition still true),
    resolved (condition cleared). A resolved alert reopens if its condition returns.
    """

    __tablename__ = "alert"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # see app.rules.engine.RULES
    horizon: Mapped[int | None] = mapped_column(Integer)  # expiry: 0 (expired), 30, 60, 90
    item_source_id: Mapped[str] = mapped_column(String(64), index=True)
    batch_source_id: Mapped[str | None] = mapped_column(String(64))
    value_at_risk: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # quantity x cost
    likely_unsold_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    payload: Mapped[dict] = mapped_column(JSONB)  # the numbers behind the alert
    status: Mapped[str] = mapped_column(String(20), index=True)
    assignee: Mapped[str | None] = mapped_column(String(60))  # username
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AlertAction(Base):
    __tablename__ = "alert_action"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alert.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(20))  # done | postponed | assigned
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assignee: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(20))  # what staff did, for "done"
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str | None] = mapped_column(Text)  # free text until roles exist
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[dict | list | int | str | float] = mapped_column(JSONB)
