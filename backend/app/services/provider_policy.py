from dataclasses import dataclass

from app.models.document import Document
from app.models.document_chunk import DocumentChunk


PROVIDER_MODE_EXTERNAL = "external"
PROVIDER_MODE_ENTERPRISE = "enterprise"
PROVIDER_MODE_LOCAL = "local"

PROVIDER_POLICY_MODE_OFF = "off"
PROVIDER_POLICY_MODE_OBSERVE = "observe"
PROVIDER_POLICY_MODE_ENFORCE = "enforce"

OPERATION_EMBEDDING = "embedding"
OPERATION_ANSWER_GENERATION = "answer_generation"
OPERATION_RERANKING = "reranking"

ALLOWED_PROVIDER_POLICY_MODES = {
    PROVIDER_POLICY_MODE_OFF,
    PROVIDER_POLICY_MODE_OBSERVE,
    PROVIDER_POLICY_MODE_ENFORCE,
}

ALLOWED_PROVIDER_MODES = {
    PROVIDER_MODE_EXTERNAL,
    PROVIDER_MODE_ENTERPRISE,
    PROVIDER_MODE_LOCAL,
}

ALLOWED_OPERATIONS = {
    OPERATION_EMBEDDING,
    OPERATION_ANSWER_GENERATION,
    OPERATION_RERANKING,
}

ALLOWED_CLASSIFICATIONS = {
    "public",
    "internal",
    "restricted",
    "confidential",
}


@dataclass(frozen=True)
class DocumentProviderPolicy:
    classification_level: str
    contains_phi: bool = False
    external_ai_approved: bool = True
    requires_local_processing: bool = False


@dataclass(frozen=True)
class ProviderPolicyDecision:
    allowed: bool
    reason: str
    required_provider_mode: str | None = None


@dataclass(frozen=True)
class ProviderPolicyAuditReport:
    allowed: bool
    details: str
    reasons: list[str]
    blocked_document_ids: list[int]


def evaluate_provider_policy(
    document_policy: DocumentProviderPolicy,
    provider_mode: str,
    operation: str,
) -> ProviderPolicyDecision:
    normalized_provider_mode = provider_mode.strip().lower()
    normalized_operation = operation.strip().lower()
    normalized_classification = document_policy.classification_level.strip().lower()

    if normalized_provider_mode not in ALLOWED_PROVIDER_MODES:
        return ProviderPolicyDecision(
            allowed=False,
            reason="unknown_provider_mode",
        )

    if normalized_operation not in ALLOWED_OPERATIONS:
        return ProviderPolicyDecision(
            allowed=False,
            reason="unknown_operation",
        )

    if normalized_classification not in ALLOWED_CLASSIFICATIONS:
        return ProviderPolicyDecision(
            allowed=False,
            reason="unknown_classification",
        )

    if normalized_provider_mode == PROVIDER_MODE_LOCAL:
        return ProviderPolicyDecision(
            allowed=True,
            reason="local_provider_allowed",
        )

    if document_policy.requires_local_processing:
        return ProviderPolicyDecision(
            allowed=False,
            reason="local_processing_required",
            required_provider_mode=PROVIDER_MODE_LOCAL,
        )

    if normalized_provider_mode == PROVIDER_MODE_EXTERNAL:
        if document_policy.contains_phi:
            return ProviderPolicyDecision(
                allowed=False,
                reason="phi_external_ai_blocked",
                required_provider_mode=PROVIDER_MODE_LOCAL,
            )

        if not document_policy.external_ai_approved:
            return ProviderPolicyDecision(
                allowed=False,
                reason="external_ai_not_approved",
            )

        if normalized_classification == "confidential":
            return ProviderPolicyDecision(
                allowed=False,
                reason="confidential_external_ai_blocked",
                required_provider_mode=PROVIDER_MODE_LOCAL,
            )

    return ProviderPolicyDecision(
        allowed=True,
        reason="provider_policy_allowed",
    )

def build_provider_policy_audit_report(
    results: list[tuple[DocumentChunk, Document]],
    provider_policy_mode: str,
    ai_provider_mode: str,
) -> ProviderPolicyAuditReport:
    documents_by_id: dict[int, Document] = {}

    for _chunk, document in results:
        documents_by_id[document.id] = document

    if not documents_by_id:
        details = (
            f"provider_policy_mode={provider_policy_mode}; "
            f"ai_provider_mode={ai_provider_mode}; "
            f"provider_policy_operation={OPERATION_ANSWER_GENERATION}; "
            "provider_policy_allowed=true; "
            "provider_policy_reasons=none; "
            "provider_policy_document_ids=none"
        )

        return ProviderPolicyAuditReport(
            allowed=True,
            details=details,
            reasons=[],
            blocked_document_ids=[],
        )

    decisions = []

    for document in documents_by_id.values():
        decision = evaluate_provider_policy(
            DocumentProviderPolicy(
                classification_level=document.classification_level,
                contains_phi=document.contains_phi,
                external_ai_approved=document.external_ai_approved,
                requires_local_processing=document.requires_local_processing,
            ),
            provider_mode=ai_provider_mode,
            operation=OPERATION_ANSWER_GENERATION,
        )

        decisions.append((document, decision))

    blocked_decisions = [
        (document, decision)
        for document, decision in decisions
        if not decision.allowed
    ]

    provider_policy_allowed = not blocked_decisions

    provider_policy_reasons = sorted(
        {
            decision.reason
            for _document, decision in blocked_decisions
        }
    )

    provider_policy_document_ids = sorted(
        {
            document.id
            for document, decision in blocked_decisions
            if not decision.allowed
        }
    )

    details = (
        f"provider_policy_mode={provider_policy_mode}; "
        f"ai_provider_mode={ai_provider_mode}; "
        f"provider_policy_operation={OPERATION_ANSWER_GENERATION}; "
        f"provider_policy_allowed={str(provider_policy_allowed).lower()}; "
        f"provider_policy_reasons={','.join(provider_policy_reasons) if provider_policy_reasons else 'none'}; "
        f"provider_policy_document_ids={','.join(str(document_id) for document_id in provider_policy_document_ids) if provider_policy_document_ids else 'none'}"
    )

    return ProviderPolicyAuditReport(
        allowed=provider_policy_allowed,
        details=details,
        reasons=provider_policy_reasons,
        blocked_document_ids=provider_policy_document_ids,
    )


def build_provider_policy_observe_audit_details(
    results: list[tuple[DocumentChunk, Document]],
    provider_policy_mode: str,
    ai_provider_mode: str,
) -> str:
    return build_provider_policy_audit_report(
        results,
        provider_policy_mode=provider_policy_mode,
        ai_provider_mode=ai_provider_mode,
    ).details
