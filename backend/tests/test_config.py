import pytest
from pydantic import ValidationError
from app.config import Settings


def test_production_requires_database_jwt_and_https_origin():
    with pytest.raises(ValidationError):
        Settings(
            app_env='production',
            database_url=None,
            jwt_secret_key=None,
            cors_allowed_origins=['http://localhost:5173'],
        )


def test_wildcard_cors_origin_is_rejected():
    with pytest.raises(ValidationError):
        Settings(cors_allowed_origins=['*'])


def test_valid_production_configuration_is_accepted():
    settings = Settings(
        app_env='production',
        database_url='postgresql+psycopg://user:password@localhost:5432/lifecare',
        jwt_secret_key='s' * 64,
        cors_allowed_origins=['https://dashboard.example.com'],
    )
    assert settings.app_env == 'production'