from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://mentor:mentor@localhost:5432/coding_mentor"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    # No app-side pooling: use behind PgBouncer (transaction mode) and in tests.
    db_null_pool: bool = False

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # LLM APIs
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""

    # LLM routing
    llm_provider_order: str = "gemini,anthropic,openai"   # fallback order
    gemini_model: str = "gemini-2.5-flash"
    anthropic_model: str = "claude-sonnet-4-6"
    openai_model: str = "gpt-4o-mini"
    llm_max_output_tokens: int = 1024
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 1          # SDK-level retries per provider before falling back
    # Gemini 2.5 thinking tokens count against max_output_tokens; 0 = off (fast,
    # cheap, fits short Socratic replies). -1 = dynamic.
    gemini_thinking_budget: int = 0

    # YouTube Data API v3
    youtube_api_key: str = ""

    # Clerk Auth
    clerk_publishable_key: str = ""
    clerk_secret_key: str = ""
    # Comma-separated origins allowed in the token's `azp` claim,
    # e.g. "http://localhost:5173,https://app.example.com". Empty = skip check.
    clerk_authorized_parties: str = ""

    # App — must be False in production. When True AND Clerk is not configured,
    # all requests are treated as a shared "dev_guest_user".
    debug: bool = False

    # CORS: comma-separated frontend origins allowed to call the API.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"

    # Observability
    log_level: str = "INFO"
    sentry_dsn: str = ""                       # empty = Sentry disabled
    sentry_environment: str = "development"
    sentry_traces_sample_rate: float = 0.0     # 0.0-1.0 performance tracing

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_chat_per_minute: int = 10      # per user
    rate_limit_chat_per_day: int = 200        # per user, resets at 00:00 UTC
    rate_limit_api_per_minute: int = 60       # per user: videos / resources
    rate_limit_public_per_minute: int = 30    # per IP: unauthenticated endpoints
    # Only enable when running behind a trusted reverse proxy / load balancer,
    # otherwise clients can spoof X-Forwarded-For to dodge IP limits.
    trust_proxy_headers: bool = False

    @property
    def dev_auth_bypass(self) -> bool:
        """Guest-user auth is only allowed in debug mode with Clerk unconfigured."""
        return self.debug and not self.clerk_secret_key

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
