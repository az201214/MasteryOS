from typing import Any, Dict
from pydantic_settings import BaseSettings

PLACEHOLDER_API_KEYS = {
    "",
    "your-gemini-api-key-here",
    "your-openai-api-key-here",
    "changeme",
    "change-me",
}


class Settings(BaseSettings):
    APP_ENV: str = "development"
    CORS_ORIGINS: str = ""
    SECRET_KEY: str = "change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    DATABASE_URL: str = "sqlite:///./mastery.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TIMEOUT_SECONDS: float = 15.0
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4.1-mini"
    OPENAI_TIMEOUT_SECONDS: float = 25.0
    GOOGLE_CLOUD_PROJECT_ID: str = ""
    GOOGLE_CLOUD_LOCATION: str = "us-central1"
    USE_FIRESTORE: bool = False
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()


def is_api_key_configured(key: str) -> bool:
    return (key or "").strip().lower() not in PLACEHOLDER_API_KEYS


def get_llm_status() -> Dict[str, Any]:
    provider = (settings.LLM_PROVIDER or "gemini").strip().lower()
    gemini_configured = is_api_key_configured(settings.GEMINI_API_KEY)
    openai_configured = is_api_key_configured(settings.OPENAI_API_KEY)

    if provider == "openai":
        llm_model = settings.OPENAI_MODEL
        llm_configured = openai_configured
    elif provider == "gemini":
        llm_model = settings.GEMINI_MODEL
        llm_configured = gemini_configured
    else:
        llm_model = settings.GEMINI_MODEL
        llm_configured = False

    return {
        "llm_provider": provider,
        "llm_model": llm_model,
        "llm_configured": llm_configured,
        "gemini_model": settings.GEMINI_MODEL,
        "gemini_configured": gemini_configured,
    }
