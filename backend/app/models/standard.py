"""Standard model: English snake_case. Rows are copied from the legacy system.

Every table has `source_id` (the legacy key, as text) and `synced_at`. Relations to other
tables use the other table's `source_id` (no foreign keys, so tables can sync in any order).
Money is Numeric(12, 2). Timestamps from the legacy system are naive pharmacy local time.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.models.base import Base

Money = Numeric(12, 2)


class _Synced:
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64))
    # Which source (installation or branch) the row came from. One source per installation today.
    source_key: Mapped[str] = mapped_column(String(40), server_default="main")

    @declared_attr.directive
    def __table_args__(cls):
        return (UniqueConstraint("source_key", "source_id", name=f"uq_{cls.__tablename__}_source"),)

    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Supplier(_Synced, Base):
    __tablename__ = "supplier"
    name: Mapped[str] = mapped_column(Text)


class Item(_Synced, Base):
    __tablename__ = "item"
    name: Mapped[str] = mapped_column(Text)
    supplier_source_id: Mapped[str | None] = mapped_column(String(64), index=True)
    min_qty: Mapped[int | None] = mapped_column(Integer)
    sell_price: Mapped[Decimal | None] = mapped_column(Money)
    barcode: Mapped[str | None] = mapped_column(String(64), index=True)


class Batch(_Synced, Base):
    __tablename__ = "batch"
    item_source_id: Mapped[str] = mapped_column(String(64), index=True)
    batch_no: Mapped[str | None] = mapped_column(Text)
    expiry_date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_cost: Mapped[Decimal | None] = mapped_column(Money)


class StockLevel(_Synced, Base):
    __tablename__ = "stock_level"
    item_source_id: Mapped[str] = mapped_column(String(64), index=True)
    quantity: Mapped[int] = mapped_column(Integer)


class SaleLine(_Synced, Base):
    __tablename__ = "sale_line"
    invoice_no: Mapped[str] = mapped_column(String(64))
    item_source_id: Mapped[str] = mapped_column(String(64), index=True)
    batch_source_id: Mapped[str | None] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    sold_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class PurchaseLine(_Synced, Base):
    __tablename__ = "purchase_line"
    purchase_no: Mapped[str] = mapped_column(String(64))
    item_source_id: Mapped[str] = mapped_column(String(64), index=True)
    batch_source_id: Mapped[str | None] = mapped_column(String(64))
    supplier_source_id: Mapped[str | None] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_cost: Mapped[Decimal] = mapped_column(Money)
    purchased_at: Mapped[datetime] = mapped_column(DateTime, index=True)


MODELS = {
    "supplier": Supplier,
    "item": Item,
    "batch": Batch,
    "stock_level": StockLevel,
    "sale_line": SaleLine,
    "purchase_line": PurchaseLine,
}
