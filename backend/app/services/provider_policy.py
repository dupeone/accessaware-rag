from dataclasses import dataclass


PROVIDER_MODE_EXTERNAL = "external"
PROVIDER_MODE_ENTERPRISE = "enterprise"
PROVIDER_MODE_LOCAL = "local"

OPERATION_EMBEDDING = "embedding"
OPERATION_ANSWER_GENERATION = "answer_generation"
OPERATION_RERANKING = "reranking"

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
