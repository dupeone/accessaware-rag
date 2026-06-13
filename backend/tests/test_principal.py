import pytest
from types import SimpleNamespace

from app.services.principal import (
    TrustedPrincipal,
    build_trusted_principal,
    resolve_principal_from_user,
)

class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *_args):
        return self

    def all(self):
        return self.rows


class FakeDb:
    def __init__(self, rows):
        self.rows = rows

    def query(self, *_args):
        return FakeQuery(self.rows)
    
def test_resolve_principal_from_user_loads_group_ids():
    db = FakeDb([
        SimpleNamespace(group_id=10),
        SimpleNamespace(group_id=20),
    ])

    user = SimpleNamespace(
        id=1,
        email="restricted.user@example.com",
        role="user",
        clearance_level="restricted",
        is_active=True,
    )

    principal = resolve_principal_from_user(
        db,
        user,
        auth_source="demo_header",
        subject="demo:restricted.user@example.com",
    )

    assert principal.user_id == 1
    assert principal.email == "restricted.user@example.com"
    assert principal.group_ids == (10, 20)
    assert principal.allowed_classifications == (
        "public",
        "internal",
        "restricted",
    )


def test_resolve_principal_from_user_rejects_inactive_user():
    db = FakeDb([])

    user = SimpleNamespace(
        id=1,
        email="inactive.user@example.com",
        role="user",
        clearance_level="restricted",
        is_active=False,
    )

    with pytest.raises(ValueError):
        resolve_principal_from_user(
            db,
            user,
            auth_source="demo_header",
            subject="demo:inactive.user@example.com",
        )    

def test_demo_principal_reports_demo_identity():
    principal = TrustedPrincipal(
        user_id=1,
        subject="demo:restricted.user@example.com",
        email="restricted.user@example.com",
        role="user",
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
        group_ids=(10, 20),
        auth_source="demo_header",
    )

    assert principal.is_demo_identity is True


def test_local_jwt_principal_reports_not_demo_identity():
    principal = TrustedPrincipal(
        user_id=1,
        subject="local:1",
        email="restricted.user@example.com",
        role="user",
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
        group_ids=(10, 20),
        auth_source="local_jwt",
    )

    assert principal.is_demo_identity is False


def test_trusted_principal_is_immutable():
    principal = TrustedPrincipal(
        user_id=1,
        subject="demo:restricted.user@example.com",
        email="restricted.user@example.com",
        role="user",
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
        group_ids=(10, 20),
        auth_source="demo_header",
    )

    with pytest.raises(AttributeError):
        principal.clearance_level = "confidential"
def test_build_trusted_principal_derives_allowed_classifications():
    principal = build_trusted_principal(
        user_id=1,
        subject="demo:restricted.user@example.com",
        email="restricted.user@example.com",
        role="user",
        clearance_level="restricted",
        group_ids=(10, 20),
        auth_source="demo_header",
    )

    assert principal.clearance_level == "restricted"
    assert principal.allowed_classifications == (
        "public",
        "internal",
        "restricted",
    )
    assert principal.group_ids == (10, 20)


def test_build_trusted_principal_normalizes_clearance_level():
    principal = build_trusted_principal(
        user_id=1,
        subject="demo:restricted.user@example.com",
        email="restricted.user@example.com",
        role="user",
        clearance_level=" Restricted ",
        group_ids=(),
        auth_source="demo_header",
    )

    assert principal.clearance_level == "restricted"
    assert principal.allowed_classifications == (
        "public",
        "internal",
        "restricted",
    )


def test_build_trusted_principal_rejects_invalid_clearance_level():
    with pytest.raises(ValueError):
        build_trusted_principal(
            user_id=1,
            subject="demo:bad.user@example.com",
            email="bad.user@example.com",
            role="user",
            clearance_level="admin",
            group_ids=(),
            auth_source="demo_header",
        )
