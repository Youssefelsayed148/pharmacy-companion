"""Weekly and monthly owner summary. Every figure says what it covers; what cannot be known is None, never zero."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import Date, and_, case, cast, func, select
from sqlalchemy.orm import Session

from app import appsettings
from app.config import settings
from app.features import source_capabilities, states
from app.models import Alert, Batch, PurchaseLine, SaleLine, Shift, SyncRun

CENT = Decimal("0.01")
# Placeholders, to be agreed with the owner
MARGIN_MIN_COVERAGE = 95  # percent of sales with a known cost, below which no margin is shown
UNUSUAL_CHANGE_PCT = 30
UNUSUAL_RETURNS_PCT = 10


def period_range(period: str, end: date) -> tuple[date, date, date, date]:
    """(from, to, previous from, previous to). week = 7 days ending on `end`. month = the calendar month up to `end`,
    compared with the same days of the month before (fewer when that month is shorter)."""
    if period == "week":
        return end - timedelta(days=6), end, end - timedelta(days=13), end - timedelta(days=7)
    start = end.replace(day=1)
    prev_last = start - timedelta(days=1)
    prev_start = prev_last.replace(day=1)
    return start, end, prev_start, min(prev_start + (end - start), prev_last)


def last_read(session: Session) -> datetime | None:
    """Local time up to which the source was last read successfully."""
    at = session.scalar(select(func.max(SyncRun.finished_at)).where(SyncRun.kind == "delta", SyncRun.status == "ok"))
    return at.astimezone().replace(tzinfo=None) if at else None


def is_behind(read_until: datetime | None, moment: datetime) -> bool:
    return read_until is None or read_until < moment - timedelta(seconds=settings.late_after_seconds(moment))


def _between(first: date, last: date):
    return and_(SaleLine.sold_at >= datetime.combine(first, time.min),
                SaleLine.sold_at < datetime.combine(last + timedelta(days=1), time.min))


def sales_totals(session: Session, first: date, last: date, until: datetime | None = None) -> dict:
    """Sales from `first` to `last`, or only up to the moment `until`."""
    value = SaleLine.quantity * SaleLine.unit_price
    gross, returns, invoices = session.execute(select(
        func.coalesce(func.sum(case((SaleLine.quantity > 0, value), else_=0)), 0),
        func.coalesce(func.sum(case((SaleLine.quantity < 0, -value), else_=0)), 0),
        func.count(func.distinct(SaleLine.invoice_no))).where(
        _between(first, last), *([SaleLine.sold_at < until] if until else []))).one()
    return {"gross": Decimal(gross).quantize(CENT), "returns": Decimal(returns).quantize(CENT),
            "net": (Decimal(gross) - Decimal(returns)).quantize(CENT), "invoices": invoices}


def estimated_margin(session: Session, first: date, last: date) -> dict | None:
    """Sales minus the purchase cost of the batches sold. An estimate, not profit: no expenses, discounts from
    suppliers or tax. None when the source cannot provide it."""
    if not {"sale_line.batch_source_id", "batch.unit_cost"} <= source_capabilities():
        return None
    value = SaleLine.quantity * SaleLine.unit_price
    known = Batch.unit_cost > 0  # a cost of 0 is a missing cost
    total, covered, revenue, cost = session.execute(select(
        func.coalesce(func.sum(func.abs(value)), 0),
        func.coalesce(func.sum(case((known, func.abs(value)), else_=0)), 0),
        func.coalesce(func.sum(case((known, value), else_=0)), 0),
        func.coalesce(func.sum(case((known, SaleLine.quantity * Batch.unit_cost), else_=0)), 0),
    ).select_from(SaleLine).outerjoin(Batch, Batch.source_id == SaleLine.batch_source_id).where(_between(first, last))).one()
    if not total:
        return None
    coverage = Decimal(covered) / Decimal(total) * 100
    shown = coverage >= MARGIN_MIN_COVERAGE and revenue > 0
    margin = Decimal(revenue) - Decimal(cost)
    return {"sales_with_cost_pct": round(float(coverage), 1), "needed_pct": MARGIN_MIN_COVERAGE,
            "amount": str(margin.quantize(CENT)) if shown else None,
            "pct": round(float(margin / Decimal(revenue) * 100), 1) if shown else None}


def _exposure(session: Session, st: dict) -> dict | None:
    """Stock value now, and the parts that need attention. The parts overlap, so they must never be added up."""
    if not st["expiry"]["enabled"]:
        return None
    value, unknown = session.execute(select(
        func.sum(Batch.quantity * Batch.unit_cost).filter(Batch.unit_cost > 0),
        func.count().filter(func.coalesce(Batch.unit_cost, 0) <= 0)).where(Batch.quantity > 0)).one()
    out = {"stock_value": "0.00" if value is None and not unknown else None if value is None else str(Decimal(value).quantize(CENT)), "batches_without_cost": unknown}
    for kind in ("expiry", "dead_stock", "overstock"):
        if not st[kind]["enabled"]:
            out[kind] = None
            continue
        total, count, known = session.execute(select(
            func.sum(Alert.value_at_risk), func.count(), func.count(Alert.value_at_risk))
            .where(Alert.kind == kind, Alert.status != "resolved")).one()
        out[kind] = {"value": "0.00" if count == 0 else None if total is None else str(Decimal(total).quantize(CENT)),
                     "count": count, "without_cost": count - known}
    return out


def _cash(session: Session, first: date, last: date) -> dict:
    rows = list(session.scalars(select(Shift).where(
        Shift.status == "closed", Shift.closed_at >= datetime.combine(first, time.min),
        Shift.closed_at < datetime.combine(last + timedelta(days=1), time.min))))
    return {"shifts": len(rows),
            "short": str(sum((-r.difference for r in rows if r.difference < 0), Decimal(0)).quantize(CENT)),
            "over": str(sum((r.difference for r in rows if r.difference > 0), Decimal(0)).quantize(CENT)),
            "shifts_with_late_data": sum(1 for r in rows if is_behind(r.sales_data_until, r.closed_at))}


def _balances(st: dict) -> dict:
    """Typed into the companion by staff. Kept apart from every figure read from the pharmacy system."""
    from app.api.credit import customers
    from app.api.dues import suppliers
    out = {"source": "companion", "customers_owe": None, "owed_to_suppliers": None, "overdue_to_suppliers": None}
    if st["credit"]["enabled"]:
        out["customers_owe"] = str(customers()["total_owed"])
    if st["dues"]["enabled"]:
        d = suppliers()
        out["owed_to_suppliers"], out["overdue_to_suppliers"] = str(d["total_due"]), str(d["total_overdue"])
    return out


def build_period(session: Session, period: str, end: date) -> dict:
    first, last, prev_first, prev_last = period_range(period, end)
    st = states(session)
    cfg = appsettings.read_settings(session)
    now = sales_totals(session, first, last)
    oldest = session.scalar(select(func.min(SaleLine.sold_at)))
    has_previous = oldest is not None and oldest.date() <= prev_first
    same_length = prev_last - prev_first == last - first
    read_until = last_read(session)
    period_end = datetime.combine(last + timedelta(days=1), time.min)
    # A period that is still running is compared with the earlier one up to the same moment, never with full days
    reached = min(m for m in (period_end, datetime.now(), read_until) if m is not None)
    compared_until = None if reached == period_end else reached - (first - prev_first)
    if compared_until and compared_until <= datetime.combine(prev_first, time.min):
        has_previous = False  # nothing of this period has been read yet
    before = sales_totals(session, prev_first, prev_last, compared_until) if has_previous else None
    day = cast(SaleLine.sold_at, Date)
    per_day = dict(session.execute(select(day, func.sum(SaleLine.quantity * SaleLine.unit_price))
                                   .where(_between(first, last)).group_by(day)).all())
    days = (last - first).days + 1
    target = appsettings.parse_target(cfg["daily_target"])
    behind = is_behind(read_until, min(datetime.now(), period_end))

    def day_total(d: date) -> str | None:
        """No sales is 0 only for a day that was read; before the first known sale and after the last read it is unknown."""
        read = oldest is not None and oldest.date() <= d and read_until is not None and d <= read_until.date()
        return str(Decimal(per_day[d]).quantize(CENT)) if d in per_day else "0.00" if read else None

    series = [{"date": d.isoformat(), "total": day_total(d)} for d in (first + timedelta(days=i) for i in range(days))]
    known = any(x["total"] is not None for x in series)
    change = None
    if before and before["net"] > 0 and same_length and known:
        change = round(float((now["net"] - before["net"]) / before["net"] * 100), 1)
    purchases = None
    if "purchase_line" in source_capabilities():
        purchases = str(Decimal(session.scalar(select(func.coalesce(
            func.sum(PurchaseLine.quantity * PurchaseLine.unit_cost), 0)).where(
            PurchaseLine.purchased_at >= datetime.combine(first, time.min),
            PurchaseLine.purchased_at < datetime.combine(last + timedelta(days=1), time.min)))).quantize(CENT))
    cash = _cash(session, first, last) if st["closing"]["enabled"] else None
    returns_pct = round(float(now["returns"] / now["gross"] * 100), 1) if now["gross"] else None

    unusual = []  # fixed rules, for staff to look into
    if change is not None and abs(change) >= UNUSUAL_CHANGE_PCT and not behind:
        unusual.append({"kind": "sales_change", "pct": change})
    if returns_pct is not None and returns_pct >= UNUSUAL_RETURNS_PCT:
        unusual.append({"kind": "returns", "pct": returns_pct})
    if cash and Decimal(cash["short"]) > 0:
        unusual.append({"kind": "cash_short", "amount": cash["short"]})

    return {
        "period": period, "from": first.isoformat(), "to": last.isoformat(),
        "currency": cfg["currency"], "source": "pharmacy_system",
        "data_until": read_until.isoformat() if read_until else None, "incomplete": behind,
        "sales": {k: None if not known else str(v) if isinstance(v, Decimal) else v for k, v in now.items()} | {"returns_pct": returns_pct},
        "previous": {"from": prev_first.isoformat(), "to": prev_last.isoformat(),
                     "net": str(before["net"]) if before else None, "change_pct": change,
                     "until": compared_until.isoformat() if compared_until and before else None},
        "series": series,
        "target": {"amount": str((target * days).quantize(CENT)),
                   "pct": round(float(now["net"] / (target * days) * 100), 1) if known else None}
        if target else None,
        "margin": estimated_margin(session, first, last),
        "purchases": purchases,
        "purchase_budget": cfg["monthly_purchase_budget"] if period == "month" else None,
        "cash": cash, "exposure": _exposure(session, st), "balances": _balances(st), "unusual": unusual,
    }


def render_period_pdf(d: dict, pharmacy_name: str | None) -> bytes:
    """One-page PDF of the figures in `d`. Nothing is computed here."""
    styles = getSampleStyleSheet()
    cur = f" {d['currency']}" if d["currency"] else ""

    def m(value) -> str:
        return "unknown" if value is None else f"{value}{cur}"

    def missing(count: int) -> str:
        return f" ({count} without a known cost, not counted)" if count else ""

    prev, margin = d["previous"], d["margin"]
    rows = [["Net sales", m(d["sales"]["net"])], ["Returns", m(d["sales"]["returns"])],
            ["Invoices", "unknown" if d["sales"]["invoices"] is None else str(d["sales"]["invoices"])],
            [f"Before ({prev['from']} to {(prev['until'] or prev['to'])[:16].replace('T', ' ')})", m(prev["net"])],
            ["Change", "unknown" if prev["change_pct"] is None else f"{prev['change_pct']:+}%"]]
    if d["target"]:
        rows.append(["Sales target", f"{m(d['target']['amount'])} ({'unknown' if d['target']['pct'] is None else str(d['target']['pct']) + '%'} reached)"])
    if margin:
        rows.append(["Estimated margin (not profit)", f"{m(margin['amount'])}, cost known for {margin['sales_with_cost_pct']}% of sales"])
    rows.append(["Purchases", m(d["purchases"])])
    if d["purchase_budget"]:
        rows.append(["Purchasing budget", m(d["purchase_budget"])])
    if d["cash"]:
        rows += [["Cash short", m(d["cash"]["short"])], ["Cash over", m(d["cash"]["over"])]]
    if d["exposure"]:
        rows.append(["Stock value now, at cost", m(d["exposure"]["stock_value"]) + missing(d["exposure"]["batches_without_cost"])])
        for kind, label in (("expiry", "of which expired or expiring in 90 days"), ("dead_stock", "of which dead stock"),
                            ("overstock", "of which too much stock")):
            if d["exposure"][kind]:
                rows.append([label, m(d["exposure"][kind]["value"]) + missing(d["exposure"][kind]["without_cost"])])
    b = d["balances"]
    if b["customers_owe"] is not None:
        rows.append(["Customers owe (typed in here)", m(b["customers_owe"])])
    if b["owed_to_suppliers"] is not None:
        rows.append(["Owed to suppliers (typed in here)", m(b["owed_to_suppliers"])])
    table = Table(rows, colWidths=[80 * mm, 90 * mm])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke)]))
    story = [Paragraph(pharmacy_name or "[Pharmacy name]", styles["Title"]),
             Paragraph(f"{'Weekly' if d['period'] == 'week' else 'Monthly'} report - {d['from']} to {d['to']}", styles["Heading2"]),
             Paragraph(f"Sales read from the pharmacy system up to {(d['data_until'] or 'unknown')[:16].replace('T', ' ')}."
                       + (" The period is not complete." if d["incomplete"] else ""), styles["Normal"]),
             Spacer(1, 6 * mm), table, Spacer(1, 4 * mm),
             Paragraph("The parts of the stock value overlap: do not add them up.", styles["Normal"])]
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title=f"Report {d['from']} to {d['to']}", leftMargin=20 * mm, rightMargin=20 * mm,
                      topMargin=20 * mm, bottomMargin=20 * mm).build(story)
    return buf.getvalue()
