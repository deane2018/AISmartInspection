from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "AI Smart Inspection"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite+aiosqlite:///./inspection.db"
    jwt_secret: str = "development-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    auto_create_tables: bool = True
    auto_seed: bool = True
    initial_admin_username: str = "admin"
    initial_admin_password: str = ""
    initial_admin_display_name: str = "系统管理员"

    prometheus_url: str = ""
    prometheus_bearer_token: str = ""
    alertmanager_url: str = ""
    alertmanager_bearer_token: str = ""
    elasticsearch_url: str = ""
    elasticsearch_username: str = ""
    elasticsearch_password: str = ""
    elasticsearch_api_key: str = ""
    integration_timeout_seconds: float = 8.0
    integration_mock_mode: bool = False
    integration_trust_env: bool = False

    scheduler_enabled: bool = True
    embedded_scheduler: bool = True
    embedded_worker: bool = True
    scheduler_poll_seconds: int = 30
    worker_poll_seconds: int = 3
    worker_stale_minutes: int = 15
    notification_max_attempts: int = 5
    webhook_encryption_key: str = ""
    frontend_base_url: str = "http://localhost:8080"

    log_level: str = Field(default="INFO")

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @model_validator(mode="after")
    def protect_production_defaults(self) -> "Settings":
        if self.app_env.lower() != "production":
            return self
        jwt_secret_lower = self.jwt_secret.lower()
        webhook_key_lower = self.webhook_encryption_key.lower()
        admin_password_lower = self.initial_admin_password.lower()
        weak_defaults = {
            "development-only-change-me",
            "change-me-in-production",
        }
        if (
            jwt_secret_lower in weak_defaults
            or jwt_secret_lower.startswith("replace")
            or len(self.jwt_secret) < 32
        ):
            raise ValueError("JWT_SECRET must be a strong value in production")
        if (
            len(self.initial_admin_password) < 12
            or admin_password_lower.startswith("replace")
        ):
            raise ValueError("INITIAL_ADMIN_PASSWORD must be changed in production")
        if (
            len(self.webhook_encryption_key) < 32
            or webhook_key_lower.startswith("replace")
        ):
            raise ValueError("WEBHOOK_ENCRYPTION_KEY must be strong in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

