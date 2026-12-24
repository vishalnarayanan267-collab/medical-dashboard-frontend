from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "Life Care BI API"
    api_prefix: str = "/api/v1"
    database_url: str | None = None
    jwt_secret_key: str | None = None
    jwt_access_token_minutes: int = Field(default=30, ge=5, le=1440)
    cors_allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def reject_wildcard_origins(cls, value):
        if "*" in value:
            raise ValueError("Wildcard CORS origins are not allowed.")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
