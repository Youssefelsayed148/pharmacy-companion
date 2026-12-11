from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.alerts import router as alerts_router
from app.api.orders import router as orders_router
from app.api.sync import router as sync_router
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    if settings.sync_enabled:
        from app.sync.scheduler import start_scheduler

        scheduler = start_scheduler()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Pharmacy Companion", lifespan=lifespan)
app.include_router(sync_router)
app.include_router(alerts_router)
app.include_router(orders_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
