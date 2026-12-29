"""FastAPI application factory and lifespan hooks for CoopFinance."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import settings
from backend.app.database import SessionLocal, init_db
from backend.app.routers import admin, auth, finances
from backend.app.seed import seed_demo_data
from backend.app.services.reminder_service import start_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database, optional seed data, and background reminder scheduler."""
    init_db()

    if settings.SEED_DEMO_DATA:
        with SessionLocal() as db:
            seed_demo_data(db)

    scheduler: BackgroundScheduler | None = None
    if settings.ENABLE_SCHEDULER:
        scheduler = start_scheduler()

    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    """Build and configure the CoopFinance FastAPI application instance."""
    application = FastAPI(
        title="CoopFinance API",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", tags=["health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "coopfinance-api"}

    application.include_router(auth.router, prefix="/api/v1")
    application.include_router(finances.router, prefix="/api/v1")
    application.include_router(admin.router, prefix="/api/v1")

    return application


app = create_app()
