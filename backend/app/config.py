from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = ""  # tried when the main model is out of quota or missing
    gemini_min_interval_seconds: float = 4.0  # spacing between Gemini calls (4 s is about 15 per minute)
    gemini_cache_enabled: bool = False  # reuse answers to identical prompts (saves free-tier quota)
    gemini_thinking_budget: int | None = None  # e.g. 0 turns "thinking" off on models that support it (much faster)

    # App
    database_url: str = "sqlite:///./travel.db"
    app_env: str = "development"
    app_contact: str = "student-project"

    # External services
    cache_path: str = "cache.db"
    osrm_base_url: str = "https://router.project-osrm.org"
    # Comma-separated list. The public Overpass servers are often busy, so several are tried in turn.
    overpass_urls: str = (
        "https://overpass-api.de/api/interpreter,"
        "https://overpass.kumi.systems/api/interpreter,"
        "https://overpass.private.coffee/api/interpreter"
    )

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)


settings = Settings()
