"""Daily report: summary data and PDF.

STAND-IN. The original module was never committed (the `reports/` line in .gitignore also matched this
source folder). This version was rewritten from docs/API.md ("Daily report") and the callers, not recovered.
It keeps the same three functions and the same JSON shape. Layout and wording of the PDF are new.
"""
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import appsettings
from app.features import enabled_alert_kinds
from app.api.sales import change_pct, day_stats
from app.models import Alert, Item, ReportRun

log = logging.getLogger(__name__)
KIND_LABEL = {"expiry": "Expiring", "shortage": "Below minimum", "dead_stock": "Dead stock",
              "stockout_risk": "Will run out", "overstock": "Overstock"}
ATTENTION_LIMIT = 5


def build_daily(session: Session, day: date) -> dict:
    """Figures for one day. Sales = sum(quantity x unit price), returns reduce it (same as /sales/overview)."""
    total, lines, invoices = day_stats(session, day)
    last_total, _, _ = day_stats(session, day - timedelta(days=7))

    rows = session.execute(
        select(Alert, Item.name)
        .outerjoin(Item, Item.source_id == Alert.item_source_id)
        .where(Alert.status == "open", Alert.kind.in_(enabled_alert_kinds(session)))
        .order_by(Alert.value_at_risk.desc().nulls_last(), Alert.id)
        .limit(ATTENTION_LIMIT)
    ).all()
    attention = [{"kind": a.kind,
                  "item_name": name or a.item_source_id,
                  "value_at_risk": str(a.value_at_risk) if a.value_at_risk is not None else None}
                 for a, name in rows]

    return {
        "date": day.isoformat(),
        "sales_total": str(total),
        "same_day_last_week_total": str(last_total),
        "change_pct": change_pct(total, last_total),
        "lines": lines,
        "invoices": invoices,
        "payment_split": None,  # the legacy data model has no payment method yet
        "attention": attention,
        "currency": appsettings.read_settings(session)["currency"],
    }


def render_pdf(data: dict, pharmacy_name: str | None) -> bytes:
    """One-page PDF of the figures in `data`. Nothing is computed here."""
    styles = getSampleStyleSheet()
    cur = f" {data['currency']}" if data["currency"] else ""
    change = ("no same-weekday figure last week" if data["change_pct"] is None
              else f"{data['change_pct']:+}% vs same weekday last week")

    story = [
        Paragraph(pharmacy_name or "[Pharmacy name]", styles["Title"]),
        Paragraph(f"Daily report - {data['date']}", styles["Heading2"]),
        Spacer(1, 6 * mm),
    ]
    summary = Table(
        [["Sales", f"{data['sales_total']}{cur}"],
         ["Same weekday last week", f"{data['same_day_last_week_total']}{cur}"],
         ["Change", change],
         ["Invoices", str(data["invoices"])],
         ["Sale lines", str(data["lines"])],
         ["Payment split", "not available yet" if data["payment_split"] is None else str(data["payment_split"])]],
        colWidths=[60 * mm, 100 * mm])
    summary.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story += [summary, Spacer(1, 8 * mm), Paragraph("Needs attention", styles["Heading3"])]

    if data["attention"]:
        table = Table(
            [["Type", "Item", "Value at risk"]] +
            [[KIND_LABEL.get(a["kind"], a["kind"]), Paragraph(a["item_name"].replace("&", "&amp;").replace("<", "&lt;"), styles["Normal"]),
              f"{a['value_at_risk']}{cur}" if a["value_at_risk"] else "-"] for a in data["attention"]],
            colWidths=[40 * mm, 85 * mm, 35 * mm], repeatRows=1)
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("ALIGN", (2, 0), (2, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(table)
    else:
        story.append(Paragraph("Nothing open.", styles["Normal"]))

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title=f"Daily report {data['date']}",
                      leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm).build(story)
    return buf.getvalue()


def generate_daily_pdf(session_factory, day: date, out_dir: Path | None = None) -> bytes:
    return logged_pdf(session_factory, day, "daily", build_daily, render_pdf, out_dir)


def logged_pdf(session_factory, day: date, kind: str, build, render, out_dir: Path | None = None) -> bytes:
    """Build the PDF for `day`, optionally save it under `out_dir`, and log the run in report_run.
    A failure is recorded as `failed` and re-raised, never swallowed."""
    with session_factory() as s:
        run = ReportRun(report_date=day, kind=kind, status="running", started_at=datetime.now(timezone.utc))
        s.add(run)
        s.commit()
        run_id = run.id
    try:
        with session_factory() as s:
            data = build(s, day)
            name = appsettings.read_settings(s)["pharmacy_name"]
        pdf = render(data, name)
        path = None
        if out_dir is not None:
            out_dir = Path(out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{kind}-{day.isoformat()}.pdf"
            path.write_bytes(pdf)
    except Exception as exc:
        with session_factory() as s:
            r = s.get(ReportRun, run_id)
            r.status, r.finished_at = "failed", datetime.now(timezone.utc)
            r.error = f"{type(exc).__name__}: {exc}"[:2000]
            s.commit()
        log.exception("%s report for %s failed", kind, day)
        raise
    with session_factory() as s:
        r = s.get(ReportRun, run_id)
        r.status, r.finished_at, r.path = "ok", datetime.now(timezone.utc), str(path) if path else None
        s.commit()
    return pdf
