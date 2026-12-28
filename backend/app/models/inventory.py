"""Per-product planning values set by the pharmacy. Kept in the companion, never written to the source."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ItemRule(Base):
    __tablename__ = "item_rule"
    __table_args__ = (CheckConstraint("reorder_point is null or reorder_point >= 0", name="ck_item_rule_reorder"),
                      CheckConstraint("pack_size is null or pack_size >= 1", name="ck_item_rule_pack"),
                      CheckConstraint("min_order_qty is null or min_order_qty >= 1", name="ck_item_rule_min_order"))

    item_source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reorder_point: Mapped[int | None] = mapped_column(Integer)  # replaces the source's minimum when set
    pack_size: Mapped[int | None] = mapped_column(Integer)  # orders are rounded up to whole packs
    min_order_qty: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[str | None] = mapped_column(String(60))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SupplierRule(Base):
    __tablename__ = "supplier_rule"
    __table_args__ = (CheckConstraint("lead_time_days is null or lead_time_days >= 0", name="ck_supplier_rule_lead"),
                      CheckConstraint("min_order_value is null or min_order_value >= 0", name="ck_supplier_rule_min_value"))

    supplier_source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)  # replaces the general lead time when set
    min_order_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    updated_by: Mapped[str | None] = mapped_column(String(60))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
