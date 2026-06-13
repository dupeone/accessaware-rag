import pytest

from app.services.clearance import allowed_classifications_for


def test_public_clearance_allows_public_only():
    assert allowed_classifications_for("public") == ["public"]


def test_internal_clearance_allows_public_and_internal():
    assert allowed_classifications_for("internal") == ["public", "internal"]


def test_restricted_clearance_allows_public_internal_and_restricted():
    assert allowed_classifications_for("restricted") == [
        "public",
        "internal",
        "restricted",
    ]


def test_confidential_clearance_allows_all_classifications():
    assert allowed_classifications_for("confidential") == [
        "public",
        "internal",
        "restricted",
        "confidential",
    ]


def test_unknown_clearance_fails_closed():
    with pytest.raises(ValueError):
        allowed_classifications_for("admin")
