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
    if settings.is_production:
        _warn_about_mock_providers(settings)
    app = FastAPI(title="SatyaScan Verification Engine", version="0.1.0")

    app.include_router(health.router)
    app.include_router(webhook_whatsapp.router)
    app.include_router(simulator.router)
    app.include_router(feedback.router)
    app.include_router(legal.router)
    app.include_router(landing.router)

    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

    return app



def _warn_about_mock_providers(settings) -> None:
    """In production a missing or half-set key silently swaps in a mock
    provider - e.g. MockAIImageDetectionProvider invents an AI-generated
    probability that real users then see. Make that loud at startup."""
    logger = get_logger(__name__)
    pairs = {
        "sightengine": (settings.sightengine_api_user, settings.sightengine_api_secret),
        "whatsapp": (settings.whatsapp_access_token, settings.whatsapp_phone_number_id),
    }
    for name, (a, b) in pairs.items():
        if bool(a) != bool(b):
            logger.error("provider_key_pair_half_set", provider=name)
    required = {
        "llm": settings.gemini_api_key or settings.openai_api_key,
        "fact_check": settings.google_fact_check_api_key,
        "web_search": settings.serper_api_key,
        "image_search": settings.google_cloud_vision_api_key,
        "ai_detection": settings.sightengine_api_user and settings.sightengine_api_secret,
        "translation": settings.google_translate_api_key,
        "whatsapp": settings.whatsapp_access_token and settings.whatsapp_phone_number_id,
        "whatsapp_app_secret": settings.whatsapp_app_secret,
        "whatsapp_verify_token": settings.whatsapp_verify_token,
    }
    for name, value in required.items():
        if not value:
            logger.error("production_provider_not_configured", provider=name, effect="mock provider or feature disabled")


app = create_app()
