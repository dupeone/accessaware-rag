import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.main import get_current_user


def test_demo_header_auth_disabled_rejects_before_user_lookup(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "demo")
    monkeypatch.setattr(settings, "demo_auth_enabled", False)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(
            x_user_email="internal.user@example.com",
            db=object(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Demo header authentication is disabled"


def test_non_demo_auth_mode_rejects_demo_header(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "local_jwt")
    monkeypatch.setattr(settings, "demo_auth_enabled", True)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(
            x_user_email="internal.user@example.com",
            db=object(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Demo header authentication is disabled"


def test_demo_header_auth_still_requires_email_when_enabled(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "demo")
    monkeypatch.setattr(settings, "demo_auth_enabled", True)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(
            x_user_email=None,
            db=object(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Missing X-User-Email header"
