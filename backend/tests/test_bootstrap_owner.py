from types import SimpleNamespace

import pytest

from scripts import bootstrap_owner


def test_owner_bootstrap_prompts_for_password_without_echo(monkeypatch):
    monkeypatch.delenv("LIFECARE_BOOTSTRAP_PASSWORD", raising=False)
    monkeypatch.setattr(bootstrap_owner.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    values = iter(["Correct-Horse-Battery-2026!", "Correct-Horse-Battery-2026!"])
    monkeypatch.setattr(bootstrap_owner.getpass, "getpass", lambda prompt: next(values))
    assert bootstrap_owner.bootstrap_password() == "Correct-Horse-Battery-2026!"


def test_owner_bootstrap_rejects_mismatched_password_confirmation(monkeypatch):
    monkeypatch.delenv("LIFECARE_BOOTSTRAP_PASSWORD", raising=False)
    monkeypatch.setattr(bootstrap_owner.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    values = iter(["Correct-Horse-Battery-2026!", "Different-Password-2026!"])
    monkeypatch.setattr(bootstrap_owner.getpass, "getpass", lambda prompt: next(values))
    with pytest.raises(RuntimeError, match="do not match"):
        bootstrap_owner.bootstrap_password()


def test_owner_bootstrap_requires_hidden_password_input_in_noninteractive_mode(monkeypatch):
    monkeypatch.delenv("LIFECARE_BOOTSTRAP_PASSWORD", raising=False)
    monkeypatch.setattr(bootstrap_owner.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    with pytest.raises(RuntimeError, match="non-interactive mode"):
        bootstrap_owner.bootstrap_password()


def test_owner_bootstrap_rejects_weak_password(monkeypatch):
    monkeypatch.setenv("LIFECARE_BOOTSTRAP_PASSWORD", "too-short")
    with pytest.raises(RuntimeError, match="at least 12 characters"):
        bootstrap_owner.bootstrap_password()
