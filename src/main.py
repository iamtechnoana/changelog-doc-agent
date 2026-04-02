"""FastAPI application — entry point for the Changelog Doc Agent API."""

from fastapi import FastAPI

from src.config import settings
from src.db.database import Base, engine
from src.logging import setup_logging
from src.webhooks.admin import router as admin_router
from src.webhooks.handlers import router as webhook_router
from src.webhooks.handlers import trigger_router

setup_logging(
    log_level=settings.app_log_level,
    json_output=not settings.debug,
)

# Create tables (Alembic manages migrations in production)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.app_name,
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
)

app.include_router(webhook_router)
app.include_router(trigger_router)
app.include_router(admin_router)


@app.get("/health")
async def health_check():
    """Health check endpoint for Docker and monitoring."""
    return {
        "status": "healthy",
        "service": settings.app_name,
    }
