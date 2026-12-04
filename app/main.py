from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.logging_conf import configure_logging, get_logger
from app.routers import feedback, health, landing, legal, simulator, webhook_whatsapp

_STATIC_DIR = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    if settings.is_production and not settings.field_encryption_key:
        # Without a fixed key every restart generates a new one, making all
        # previously encrypted phone numbers unreadable - loud, not silent.
        get_logger(__name__).error(
            "field_encryption_key_missing",
            detail="FIELD_ENCRYPTION_KEY is unset in production; encrypted data will not survive a restart",
        )
    app = FastAPI(title="SatyaScan Verification Engine", version="0.1.0")

    app.include_router(health.router)
    app.include_router(webhook_whatsapp.router)
    app.include_router(simulator.router)
    app.include_router(feedback.router)
    app.include_router(legal.router)
    app.include_router(landing.router)

    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

    return app


app = create_app()
