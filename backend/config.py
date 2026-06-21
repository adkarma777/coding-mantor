from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://mentor:mentor@localhost:5432/coding_mentor"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # LLM APIs
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""

    # YouTube Data API v3
    youtube_api_key: str = ""

    # Clerk Auth
    clerk_publishable_key: str = ""
    clerk_secret_key: str = ""

    # App
    debug: bool = True

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()