from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = ""  # tried when the main model is out of quota or missing
    gemini_min_interval_seconds: float = 4.0  # spacing between Gemini calls
    gemini_cache_enabled: bool = False  # reuse answers to identical prompts (saves free-tier quota)
    gemini_thinking_budget: int | None = None  # 0 turns "thinking" off on models that support it
    freellmapi_key: str = ""
    freellmapi_base_url: str = "https://freellmapi.com/v1"
    freellmapi_model: str = ""
    freellmapi_min_interval_seconds: float = 13.0
    llm_provider: str = "auto"  # auto | freellmapi | gemini

    # Database. Use postgresql://... in production.
    database_url: str = "sqlite:///./travel.db"

    # App and security
    app_env: str = "development"  # development | production
    app_contact: str = "student-project"
    secret_key: str = ""  # required in production: a random string of 32+ characters
    token_hours: int = 72  # how long a sign-in lasts
    cors_origins: str = "http://localhost:5173"  # comma-separated list of frontend addresses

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
