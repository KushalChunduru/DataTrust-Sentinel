import secrets
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings


def _env(*names: str) -> AliasChoices:
    return AliasChoices(*(f"DTS_{name}" for name in names))


class Settings(BaseSettings):
    model_config = {"env_prefix": "DTS_", "env_file": ".env", "extra": "ignore"}

    DATABASE_URL: str = "postgresql+asyncpg://datatrust:datatrust@localhost:5432/datatrust"
    DATABASE_ECHO: bool = False

    REDIS_URL: str = "redis://localhost:6379/0"

    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        15, gt=0, validation_alias=_env("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "ACCESS_TOKEN_EXPIRE_MINUTES")
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        7, gt=0, validation_alias=_env("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "REFRESH_TOKEN_EXPIRE_DAYS")
    )
    ALGORITHM: Literal["HS256", "HS384", "HS512"] = Field("HS256", validation_alias=_env("JWT_ALGORITHM", "ALGORITHM"))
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
    PROFILING_SAMPLE_SIZE: int = Field(100_000, gt=0)
    PROFILING_SAMPLE_THRESHOLD: int = Field(1_000_000, gt=0)
    UPLOAD_DIR: str = "/tmp/datatrust_uploads"
    ANOMALY_DETECTION_CONTAMINATION: float = Field(0.1, gt=0, le=0.5)
    TRUST_SCORE_WEIGHTS: dict[str, float] = {}
    DRIFT_REFERENCE: Literal["first", "previous", "rolling30"] = "first"
    ALERT_DEDUP_SECONDS: int = Field(3600, ge=0)
    LOG_FORMAT: Literal["json", "text"] = "json"
    LOG_FILE: str = ""

    SECRET_KEY_IS_EPHEMERAL: bool = False

    @field_validator("DATABASE_URL")
    @classmethod
    def _database_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must start with postgresql+asyncpg://")
        return value

    @field_validator("REDIS_URL")
    @classmethod
    def _redis_url(cls, value: str) -> str:
        if not value.startswith(("redis://", "rediss://", "unix://")):
            raise ValueError("REDIS_URL must be a redis:// URL")
        return value

    @field_validator("TRUST_SCORE_WEIGHTS")
    @classmethod
    def _weights(cls, value: dict[str, float]) -> dict[str, float]:
        if value and abs(sum(value.values()) - 1.0) > 0.01:
            raise ValueError("TRUST_SCORE_WEIGHTS must sum to 1.0")
        return value

    @model_validator(mode="after")
    def _replace_insecure_secret(self):
        # A placeholder or short key would let anyone forge tokens.
        if self.SECRET_KEY.startswith("change-me") or len(self.SECRET_KEY) < 32:
            self.SECRET_KEY = secrets.token_urlsafe(48)
            self.SECRET_KEY_IS_EPHEMERAL = True
        return self


settings = Settings()
