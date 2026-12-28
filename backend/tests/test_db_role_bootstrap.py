import pytest

from scripts.bootstrap_runtime_role import validate_role_password


@pytest.mark.parametrize("role", ["lifecare_owner", "postgres", "admin", "other"])
def test_only_fixed_migration_and_api_roles_are_allowed(role):
    with pytest.raises(ValueError, match="fixed LifeCare migration and API roles"):
        validate_role_password(role, "a" * 64)


@pytest.mark.parametrize("password", ["", "short", "g" * 64, "a" * 63])
def test_role_password_must_be_32_to_64_random_bytes_in_hex(password):
    with pytest.raises(ValueError, match="32–64 random bytes encoded as hex"):
        validate_role_password("lifecare_app", password)


def test_role_password_accepts_64_character_hex():
    validate_role_password("lifecare_app", "aB09" * 16)
