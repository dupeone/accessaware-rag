import pytest

from app.services.principal import TrustedPrincipal, build_trusted_principal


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
