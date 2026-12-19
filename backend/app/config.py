from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    database_url: str = "sqlite:///./travel.db"
    app_env: str = "development"
    app_contact: str = "student-project"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()