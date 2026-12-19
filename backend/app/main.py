from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dev import router as dev_router
from app.config import settings

app = FastAPI(title="Multi-Agent Travel Planner API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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