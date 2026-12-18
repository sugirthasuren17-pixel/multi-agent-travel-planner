from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(title="Multi-Agent Travel Planner API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://stunning-fishstick-4j9x4rq6747phpv7-5173.app.github.dev",

        ],  # the React dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "environment": settings.app_env,
        "gemini_key_loaded": bool(settings.gemini_api_key),
    }