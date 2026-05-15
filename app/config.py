from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Notification & Scheduling API"
    secret_key: str = "change-me-in-production-use-openssl-rand-hex-32"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    database_url: str = "sqlite:///./notifications.db"
    scheduler_interval_seconds: float = 5.0
    scheduler_enabled: bool = True
    require_admin_for_template_mutations: bool = False
    allow_past_scheduling: bool = False
    schedule_clock_skew_grace_seconds: int = 600
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    @field_validator("allow_past_scheduling", mode="before")
    @classmethod
    def _coerce_allow_past_scheduling(cls, v: object) -> bool:
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)

    @field_validator("require_admin_for_template_mutations", mode="before")
    @classmethod
    def _coerce_require_admin_templates(cls, v: object) -> bool:
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)

    @field_validator("scheduler_enabled", mode="before")
    @classmethod
    def _coerce_scheduler_enabled(cls, v: object) -> bool:
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)


settings = Settings()
