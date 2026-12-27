from functools import lru_cache
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    app_env: str = "development"
    app_name: str = "Life Care BI API"
    api_prefix: str = "/api/v1"
    database_url: str | None = None
    jwt_secret_key: str | None = None
    jwt_access_token_minutes: int = Field(default=15, ge=5, le=60)
    refresh_token_days: int = Field(default=7, ge=1, le=30)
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

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.app_env.lower() == "production":
            if not self.database_url:
                raise ValueError("DATABASE_URL is required in production.")
            if not self.jwt_secret_key or len(self.jwt_secret_key.encode("utf-8")) < 32:
                raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes in production.")
            if not self.cors_allowed_origins or any(not origin.startswith("https://") for origin in self.cors_allowed_origins):
                raise ValueError("Production CORS origins must be explicit HTTPS origins.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
