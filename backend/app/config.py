import secrets

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "DTS_", "env_file": ".env", "extra": "ignore"}

    DATABASE_URL: str = "postgresql+asyncpg://datatrust:datatrust@localhost:5432/datatrust"
    DATABASE_ECHO: bool = False

    REDIS_URL: str = "redis://localhost:6379/0"

    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALGORITHM: str = "HS256"
    BCRYPT_ROUNDS: int = 12

    RATE_LIMIT_LOGIN: int = 5
    RATE_LIMIT_DEFAULT: int = 100
    RATE_LIMIT_ANONYMOUS: int = 20
    RATE_LIMIT_EXPENSIVE: int = 10
    RATE_LIMIT_UPLOAD: int = 5

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@datatrust-sentinel.local"
    SMTP_TLS: bool = False

    SLACK_WEBHOOK_URL: str = ""
    PAGERDUTY_ROUTING_KEY: str = ""

    LLM_PROVIDER: str = "openai"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = "gpt-4"

    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    LOG_LEVEL: str = "INFO"
    MAX_UPLOAD_SIZE_MB: int = 100
    PROFILING_SAMPLE_SIZE: int = 10000

    SECRET_KEY_IS_EPHEMERAL: bool = False

    @model_validator(mode="after")
    def _replace_insecure_secret(self):
        # A placeholder or short key would let anyone forge tokens.
        if self.SECRET_KEY.startswith("change-me") or len(self.SECRET_KEY) < 32:
            self.SECRET_KEY = secrets.token_urlsafe(48)
            self.SECRET_KEY_IS_EPHEMERAL = True
        return self


settings = Settings()
