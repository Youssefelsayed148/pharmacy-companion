from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.notifications import router as notifications_router
from app.api.activity import router as activity_router
from app.api.auth import router as auth_router
from app.api.backups import router as backups_router
from app.api.users import router as users_router
from app.api.credit import router as credit_router
from app.api.dues import router as dues_router
from app.api.shifts import router as shifts_router
from app.api.alerts import router as alerts_router
from app.api.assistant import router as assistant_router
from app.api.events import router as events_router
from app.api.kpi import router as kpi_router
from app.api.orders import router as orders_router
from app.api.reports import router as reports_router
from app.api.sales import router as sales_router
from app.api.search import router as search_router
from app.api.settings import router as settings_router
from app.api.stock import router as stock_router
from app.api.sync import router as sync_router
from app.api.features import router as features_router
from app.api.inventory import router as inventory_router
from app.api.automation import router as automation_router
from app.api.copilot import router as copilot_router
from app.api.tasks import router as tasks_router
from app.api.source import router as source_router
from app.api.system import router as system_router
from app.config import settings
from app.http_guard import NoStore
from app.version import VERSION


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    if settings.sync_enabled:
        from app.sync.scheduler import start_scheduler

        scheduler = start_scheduler()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Pharmacy Companion", version=VERSION, lifespan=lifespan)
app.add_middleware(NoStore)
app.include_router(system_router)
app.include_router(sync_router)
app.include_router(alerts_router)
for r in (orders_router, assistant_router, events_router, kpi_router, reports_router,
          sales_router, search_router, settings_router, stock_router, shifts_router, credit_router, dues_router, notifications_router,
          auth_router, users_router, activity_router, backups_router, features_router, source_router, inventory_router,
          tasks_router, automation_router, copilot_router):
    app.include_router(r)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": VERSION}
