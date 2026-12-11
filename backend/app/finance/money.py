"""Money logic for Phase 4. Pure functions, tested directly (see tests/test_finance.py)."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

CENT = Decimal("0.01")
BUCKETS = ("0_30", "31_60", "61_90", "91_plus")


def q(x) -> Decimal:
    return Decimal(x).quantize(CENT)


def expected_cash(opening_float: Decimal, sales_total: Decimal, non_cash_total: Decimal) -> Decimal:
    """Cash that should be in the drawer: float + sales - what was paid by card or other non-cash."""
    return q(opening_float + sales_total - non_cash_total)


def cash_difference(counted: Decimal, expected: Decimal) -> Decimal:
    """Positive = more cash than expected (over), negative = short."""
    return q(counted - expected)


def _bucket(days: int) -> str:
    if days <= 30:
        return "0_30"
    if days <= 60:
        return "31_60"
    if days <= 90:
        return "61_90"
    return "91_plus"


@dataclass
class Aged:
    balance: Decimal  # charges - payments; negative means the customer has paid ahead
    buckets: dict[str, Decimal]
    oldest_open_charge: date | None


def credit_ageing(entries: list[tuple[str, Decimal, date]], today: date) -> Aged:
    """entries: (kind, amount, entry_date) for one customer, voided ones already removed.
    Payments are applied to the oldest charges first; what is left of each charge is aged
    by the days since that charge."""
    charges = sorted((e for e in entries if e[0] == "charge"), key=lambda e: e[2])
    paid = sum((e[1] for e in entries if e[0] == "payment"), Decimal(0))
    total = sum((e[1] for e in charges), Decimal(0))
    buckets = {b: Decimal(0) for b in BUCKETS}
    oldest = None
    for _, amount, d in charges:
        take = min(paid, amount)
        paid -= take
        left = amount - take
        if left > 0:
            buckets[_bucket((today - d).days)] += left
            oldest = oldest or d
    paid_all = sum((e[1] for e in entries if e[0] == "payment"), Decimal(0))
    return Aged(q(total - paid_all), {k: q(v) for k, v in buckets.items()}, oldest)


@dataclass
class Dues:
    due: Decimal  # unpaid invoices - (payments beyond that is ignored here, see credit_left)
    overdue: Decimal
    credit_left: Decimal  # paid more than invoiced
    next_due: date | None  # earliest due date among unpaid remainders


def supplier_dues(invoices: list[tuple[Decimal, date | None, date]], payments: list[Decimal],
                  today: date) -> Dues:
    """invoices: (amount, due_date, invoice_date). Payments go to the earliest-due invoice first
    (no due date last). overdue = unpaid remainder of invoices whose due date is before today."""
    paid = sum(payments, Decimal(0))
    ordered = sorted(invoices, key=lambda i: (i[1] is None, i[1] or date.max, i[2]))
    due = overdue = Decimal(0)
    next_due = None
    for amount, due_date, _ in ordered:
        take = min(paid, amount)
        paid -= take
        left = amount - take
        if left > 0:
            due += left
            if due_date is not None:
                if due_date < today:
                    overdue += left
                next_due = next_due or due_date
    return Dues(q(due), q(overdue), q(paid), next_due)
