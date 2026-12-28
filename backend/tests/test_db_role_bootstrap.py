import pytest

from scripts.bootstrap_runtime_role import validate_runtime_role


def test_runtime_role_requires_fixed_non_owner_identity():
    with pytest.raises(ValueError, match="fixed lifecare_app"):
        validate_runtime_role("lifecare_owner", "a" * 64)


@pytest.mark.parametrize("password", ["", "short", "g" * 64, "a" * 63])
def test_runtime_role_rejects_weak_or_invalid_password(password):
    with pytest.raises(ValueError, match="32–64 random bytes encoded as hex"):
        validate_runtime_role("lifecare_app", password)


def test_runtime_role_accepts_64_character_hex_password():
    validate_runtime_role("lifecare_app", "aB09" * 16)
