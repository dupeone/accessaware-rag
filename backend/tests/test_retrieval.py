from app.services import retrieval
from app.services.principal import TrustedPrincipal


class FakeQuery:
    def __init__(self):
        self.ordered_after_access_filter = False
        self.access_filter_applied = False

    def join(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        self.ordered_after_access_filter = self.access_filter_applied
        return self

    def limit(self, *args, **kwargs):
        return self

    def all(self):
        return []


class FakeDb:
    def __init__(self):
        self.query_obj = FakeQuery()

    def query(self, *args, **kwargs):
        return self.query_obj


def test_retrieval_applies_access_filters_when_source_is_omitted(monkeypatch):
    db = FakeDb()

    principal = TrustedPrincipal(
        user_id=1,
        subject="internal.user@example.com",
        email="internal.user@example.com",
        role="user",
        clearance_level="internal",
        group_ids=(),
        allowed_classifications=("public", "internal"),
        auth_source="test",
    )

    access_filter_called = {"value": False}

    def fake_embed_text(text):
        return [0.0, 0.0, 0.0]

    def fake_apply_document_access_filters_for_principal(query, db, principal):
        access_filter_called["value"] = True
        query.access_filter_applied = True
        return query, ["public", "internal"]

    def fake_get_principal_access_control_audit_details(principal):
        return "test audit details"

    monkeypatch.setattr(retrieval, "embed_text", fake_embed_text)
    monkeypatch.setattr(
        retrieval,
        "apply_document_access_filters_for_principal",
        fake_apply_document_access_filters_for_principal,
    )
    monkeypatch.setattr(
        retrieval,
        "get_principal_access_control_audit_details",
        fake_get_principal_access_control_audit_details,
    )

    result = retrieval.retrieve_authorized_chunks(
        db=db,
        question="What is the deductible?",
        principal=principal,
        source=None,
        limit=3,
    )

    assert access_filter_called["value"] is True
    assert db.query_obj.ordered_after_access_filter is True
    assert result.allowed_classifications == ["public", "internal"]
    assert result.source_filter is None
    assert result.results == []
