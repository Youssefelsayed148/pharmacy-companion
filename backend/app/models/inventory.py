"""Per-product planning values set by the pharmacy. Kept in the companion, never written to the source."""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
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
