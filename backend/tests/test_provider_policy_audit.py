from app.services.provider_policy import (
    PROVIDER_MODE_EXTERNAL,
    PROVIDER_POLICY_MODE_ENFORCE,
    build_provider_policy_audit_report,
    build_provider_policy_observe_audit_details,
)
from app.models.document import Document
from app.models.document_chunk import DocumentChunk


def test_provider_policy_audit_uses_configured_modes_when_no_results():
    details = build_provider_policy_observe_audit_details(
        [],
        provider_policy_mode="observe",
        ai_provider_mode="external",
    )

    assert "provider_policy_mode=observe" in details
    assert "ai_provider_mode=external" in details
    assert "provider_policy_operation=answer_generation" in details
    assert "provider_policy_allowed=true" in details
    assert "provider_policy_reasons=none" in details
    assert "provider_policy_document_ids=none" in details


def test_provider_policy_audit_uses_configured_ai_provider_mode_for_decision():
    document = Document(
        id=123,
        filename="phi.txt",
        source="test",
        classification_level="restricted",
        sha256_hash="abc",
        contains_phi=True,
        external_ai_approved=True,
        requires_local_processing=False,
    )

    chunk = DocumentChunk(
        id=456,
        document_id=123,
        chunk_index=0,
        content="test content",
        embedding=[0.0] * 1536,
        token_count=2,
    )

    external_details = build_provider_policy_observe_audit_details(
        [(chunk, document)],
        provider_policy_mode="observe",
        ai_provider_mode="external",
    )

    local_details = build_provider_policy_observe_audit_details(
        [(chunk, document)],
        provider_policy_mode="observe",
        ai_provider_mode="local",
    )

    assert "provider_policy_allowed=false" in external_details
    assert "provider_policy_reasons=phi_external_ai_blocked" in external_details
    assert "provider_policy_document_ids=123" in external_details

    assert "ai_provider_mode=local" in local_details
    assert "provider_policy_allowed=true" in local_details
    assert "provider_policy_reasons=none" in local_details


def test_provider_policy_audit_report_exposes_allowed_boolean_for_enforce_mode():
    document = Document(
        id=123,
        filename="confidential.txt",
        source="test",
        classification_level="confidential",
        sha256_hash="abc",
        contains_phi=False,
        external_ai_approved=True,
        requires_local_processing=False,
    )

    chunk = DocumentChunk(
        id=456,
        document_id=123,
        chunk_index=0,
        content="confidential content",
        embedding=[0.0] * 1536,
        token_count=2,
    )

    report = build_provider_policy_audit_report(
        [(chunk, document)],
        provider_policy_mode=PROVIDER_POLICY_MODE_ENFORCE,
        ai_provider_mode=PROVIDER_MODE_EXTERNAL,
    )

    assert report.allowed is False
    assert report.blocked_document_ids == [123]
    assert report.reasons == ["confidential_external_ai_blocked"]
    assert "provider_policy_mode=enforce" in report.details
    assert "ai_provider_mode=external" in report.details
    assert "provider_policy_allowed=false" in report.details
    assert "provider_policy_reasons=confidential_external_ai_blocked" in report.details
    assert "provider_policy_document_ids=123" in report.details
