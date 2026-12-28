"""Phase 4 tables: shift closing, customer credit, supplier dues.

All of these are entered in the companion. Nothing here is written to the legacy database.
Mistakes are corrected by voiding an entry (voided_at), never by deleting it.
Shift times are naive pharmacy local time, like the synced sale times they are compared with.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String,
                        Text, UniqueConstraint, func, text)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

Money = Numeric(12, 2)


class Shift(Base):
    """A cash shift. Expected cash is computed only when the shift is closed (blind count)."""

    __tablename__ = "shift"
    __table_args__ = (
        Index("uq_one_open_shift", "status", unique=True, postgresql_where=text("status = 'open'")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(10))  # open | closed
    opened_at: Mapped[datetime] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    opened_by: Mapped[str | None] = mapped_column(Text)
    closed_by: Mapped[str | None] = mapped_column(Text)
    opening_float: Mapped[Decimal] = mapped_column(Money, default=0)
    # Filled at close:
    counted_cash: Mapped[Decimal | None] = mapped_column(Money)
    non_cash_total: Mapped[Decimal | None] = mapped_column(Money)  # card etc., typed by the cashier
    sales_total: Mapped[Decimal | None] = mapped_column(Money)
    expected_cash: Mapped[Decimal | None] = mapped_column(Money)
    difference: Mapped[Decimal | None] = mapped_column(Money)  # counted - expected
    note: Mapped[str | None] = mapped_column(Text)
    sales_data_until: Mapped[datetime | None] = mapped_column(DateTime)  # last successful read at closing time


class Customer(Base):
    __tablename__ = "customer"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    code: Mapped[str | None] = mapped_column(String(40), unique=True)
    phone: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CreditEntry(Base):
    __tablename__ = "credit_entry"
    __table_args__ = (CheckConstraint("amount > 0"), CheckConstraint("kind in ('charge','payment')"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # charge (customer owes more) | payment
    amount: Mapped[Decimal] = mapped_column(Money)
    entry_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SupplierInvoice(Base):
    __tablename__ = "supplier_invoice"
    __table_args__ = (CheckConstraint("amount > 0"), UniqueConstraint("supplier_source_id", "purchase_no"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_source_id: Mapped[str] = mapped_column(String(64), index=True)
    invoice_no: Mapped[str | None] = mapped_column(Text)
    invoice_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)  # none = no due date, never overdue
    amount: Mapped[Decimal] = mapped_column(Money)
    purchase_no: Mapped[str | None] = mapped_column(String(64))  # set when made from a synced purchase; unique per supplier
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SupplierPayment(Base):
    __tablename__ = "supplier_payment"
    __table_args__ = (CheckConstraint("amount > 0"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_source_id: Mapped[str] = mapped_column(String(64), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    paid_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
