from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.dev import router as dev_router
from app.api.trips import router as trips_router
from app.config import settings


def check_production_settings(current) -> None:
    """Refuse to start in production with a weak or missing secret: anyone could forge sign-in tokens otherwise."""
    if current.app_env == "production" and len(current.secret_key) < 32:
        raise RuntimeError("Set SECRET_KEY to a random string of at least 32 characters before starting in production.")


check_production_settings(settings)

app = FastAPI(title="Wayfinder: Multi-Agent Travel Planner API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(trips_router)

# Test endpoints exist only in development.
if settings.app_env == "development":
    app.include_router(dev_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "environment": settings.app_env,
        "gemini_key_loaded": bool(settings.gemini_api_key),
    }
