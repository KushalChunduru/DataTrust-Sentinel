from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "DTS_", "env_file": ".env", "extra": "ignore"}

    DATABASE_URL: str = "postgresql+asyncpg://datatrust:datatrust@localhost:5432/datatrust"
    DATABASE_ECHO: bool = False

    REDIS_URL: str = "redis://localhost:6379/0"

    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALGORITHM: str = "HS256"

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@datatrust-sentinel.local"
    SMTP_TLS: bool = False

    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""

    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    LOG_LEVEL: str = "INFO"


settings = Settings()
