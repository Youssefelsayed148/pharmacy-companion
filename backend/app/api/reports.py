from fastapi import Depends
from app.auth import CurrentUser, Pharmacist, log_activity, require
from datetime import date as Date

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.db import get_session_factory
from app.features import require_feature
from app.reports.daily import build_daily, generate_daily_pdf

router = APIRouter(dependencies=[Pharmacist, require_feature("reports")])


@router.get("/reports/daily")
def daily(day: Date | None = Query(None, alias="date")) -> dict:
    """Summary for one day (default today)."""
    with get_session_factory()() as s:
        return build_daily(s, day or Date.today())


@router.get("/reports/daily.pdf")
def daily_pdf(day: Date | None = Query(None, alias="date"), user: CurrentUser = Depends(require("pharmacist"))) -> Response:
    """The same summary as a PDF. Every download is logged in report_run."""
    day = day or Date.today()
    pdf = generate_daily_pdf(get_session_factory(), day)
    log_activity(user, "report_pdf_downloaded", day.isoformat())
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=daily-{day.isoformat()}.pdf"})
