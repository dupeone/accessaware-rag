from types import SimpleNamespace

from app.services.access_control import (
    can_principal_access_document,
    get_principal_access_control_audit_details,
)
from app.services.principal import TrustedPrincipal


class FakeGrantQuery:
    def __init__(self, db):
        self.db = db

    def filter(self, *_args):
        return self

    def first(self):
        self.db.query_count += 1

        if not self.db.first_results:
            return None

        return self.db.first_results.pop(0)


class FakeDb:
    def __init__(self, first_results=None):
        self.first_results = list(first_results or [])
        self.query_count = 0

    def query(self, *_args):
        return FakeGrantQuery(self)


def make_document(
    document_id=1,
    classification_level="internal",
):
    return SimpleNamespace(
        id=document_id,
        classification_level=classification_level,
    )


def make_principal(
    user_id=1,
    clearance_level="internal",
    allowed_classifications=("public", "internal"),
    group_ids=(),
):
    return TrustedPrincipal(
        user_id=user_id,
        subject="demo:user@example.com",
        email="user@example.com",
        role="user",
        clearance_level=clearance_level,
        allowed_classifications=allowed_classifications,
        group_ids=group_ids,
        auth_source="demo_header",
    )


def test_principal_can_access_document_with_allowed_classification_and_no_grants():
    db = FakeDb(first_results=[None])
    document = make_document(classification_level="internal")
    principal = make_principal(clearance_level="internal")

    assert can_principal_access_document(db, document, principal) is True
    assert db.query_count == 1


def test_principal_cannot_access_document_with_denied_classification():
    db = FakeDb()
    document = make_document(classification_level="restricted")
    principal = make_principal(
        clearance_level="internal",
        allowed_classifications=("public", "internal"),
    )

    assert can_principal_access_document(db, document, principal) is False
    assert db.query_count == 0

def test_grant_cannot_bypass_classification_denial():
    db = FakeDb(
        first_results=[
            SimpleNamespace(id=100),
            SimpleNamespace(id=101),
        ]
    )
    document = make_document(classification_level="restricted")
    principal = make_principal(
        user_id=7,
        clearance_level="internal",
        allowed_classifications=("public", "internal"),
        group_ids=(42,),
    )

    assert can_principal_access_document(db, document, principal) is False
    assert db.query_count == 0

def test_principal_can_access_grant_protected_document_with_matching_user_grant():
    db = FakeDb(
        first_results=[
            SimpleNamespace(id=100),
            SimpleNamespace(id=101),
        ]
    )
    document = make_document(classification_level="restricted")
    principal = make_principal(
        user_id=7,
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
    )

    assert can_principal_access_document(db, document, principal) is True
    assert db.query_count == 2

def test_principal_can_access_grant_protected_document_with_matching_group_grant():
    db = FakeDb(
        first_results=[
            SimpleNamespace(id=100),
            SimpleNamespace(id=101),
        ]
    )
    document = make_document(classification_level="restricted")
    principal = make_principal(
        user_id=7,
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
        group_ids=(42,),
    )

    assert can_principal_access_document(db, document, principal) is True
    assert db.query_count == 2

def test_principal_cannot_access_grant_protected_document_with_wrong_group():
    db = FakeDb(
        first_results=[
            SimpleNamespace(id=100),
            None,
        ]
    )
    document = make_document(classification_level="restricted")
    principal = make_principal(
        user_id=7,
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
        group_ids=(999,),
    )

    assert can_principal_access_document(db, document, principal) is False
    assert db.query_count == 2

def test_principal_cannot_access_grant_protected_document_without_matching_grant():
    db = FakeDb(
        first_results=[
            SimpleNamespace(id=100),
            None,
        ]
    )
    document = make_document(classification_level="restricted")
    principal = make_principal(
        user_id=7,
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
    )

    assert can_principal_access_document(db, document, principal) is False
    assert db.query_count == 2


def test_confidential_principal_uses_existing_bypass_after_classification_check():
    db = FakeDb()
    document = make_document(classification_level="restricted")
    principal = make_principal(
        clearance_level="confidential",
        allowed_classifications=("public", "internal", "restricted", "confidential"),
    )

    assert can_principal_access_document(db, document, principal) is True
    assert db.query_count == 0

def test_principal_access_control_audit_details_include_auth_context():
    principal = make_principal(
        clearance_level="restricted",
        allowed_classifications=("public", "internal", "restricted"),
        group_ids=(10, 20),
    )

    details = get_principal_access_control_audit_details(principal)

    assert "access_control=classification_and_grants" in details
    assert "classification_filter_applied=true" in details
    assert "grant_filter_applied=true" in details
    assert "grant_filter_mode=enforced" in details
    assert "allowed_classifications=public,internal,restricted" in details
    assert "user_group_ids=10,20" in details
    assert "auth_source=demo_header" in details
    assert "is_demo_identity=true" in details
