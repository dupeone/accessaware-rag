import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.main import upload_document
from app.services.principal import TrustedPrincipal


class FakeDb:
    def __init__(self):
        self.added = []
        self.commits = 0
        self.refreshed = []

    def add(self, item):
        self.added.append(item)

    def commit(self):
        self.commits += 1

    def refresh(self, item):
        self.refreshed.append(item)


class FakeUploadFile:
    filename = "blocked-confidential.txt"
    content_type = "text/plain"

    def __init__(self):
        self.read_called = False

    async def read(self):
        self.read_called = True
        raise AssertionError("file.read() should not be called when upload is provider-policy blocked")


@pytest.mark.anyio
async def test_upload_enforce_blocks_embedding_before_file_read(monkeypatch):
    monkeypatch.setattr(settings, "provider_policy_mode", "enforce")
    monkeypatch.setattr(settings, "ai_provider_mode", "external")

    def fail_if_embedding_called(_text):
        raise AssertionError("embed_text() should not be called when upload is provider-policy blocked")

    monkeypatch.setattr("app.main.embed_text", fail_if_embedding_called)

    fake_file = FakeUploadFile()
    fake_db = FakeDb()
    principal = TrustedPrincipal(
        user_id=1,
        subject="demo:confidential.user@example.com",
        email="confidential.user@example.com",
        role="user",
        clearance_level="confidential",
        allowed_classifications=("public", "internal", "restricted", "confidential"),
        group_ids=(),
        auth_source="demo_header",
    )

    with pytest.raises(HTTPException) as exc_info:
        await upload_document(
            file=fake_file,
            classification_level="confidential",
            source="test-upload",
            contains_phi=False,
            external_ai_approved=True,
            requires_local_processing=False,
            principal=principal,
            db=fake_db,
        )

    assert exc_info.value.status_code == 403
    assert fake_file.read_called is False
    assert fake_db.commits == 1

    assert len(fake_db.added) == 1
    audit_event = fake_db.added[0]

    assert audit_event.event_type == "DOCUMENT_UPLOAD_BLOCKED"
    assert audit_event.user_email == "confidential.user@example.com"
    assert audit_event.user_id == 1
    assert audit_event.route == "POST /documents/upload"
    assert "provider_policy_operation=embedding" in audit_event.details
    assert "provider_policy_allowed=false" in audit_event.details
    assert "provider_policy_reason=confidential_external_ai_blocked" in audit_event.details
    assert "provider_policy_enforced=true" in audit_event.details
