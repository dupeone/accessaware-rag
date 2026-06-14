from app.services.provider_policy import (
    OPERATION_ANSWER_GENERATION,
    OPERATION_EMBEDDING,
    PROVIDER_MODE_ENTERPRISE,
    PROVIDER_MODE_EXTERNAL,
    PROVIDER_MODE_LOCAL,
    DocumentProviderPolicy,
    evaluate_provider_policy,
)


def test_external_provider_allowed_for_public_approved_document():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="public",
            external_ai_approved=True,
        ),
        provider_mode=PROVIDER_MODE_EXTERNAL,
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is True
    assert decision.reason == "provider_policy_allowed"


def test_external_provider_blocked_when_external_ai_not_approved():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="internal",
            external_ai_approved=False,
        ),
        provider_mode=PROVIDER_MODE_EXTERNAL,
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is False
    assert decision.reason == "external_ai_not_approved"


def test_external_provider_blocked_for_phi_document():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="restricted",
            contains_phi=True,
            external_ai_approved=True,
        ),
        provider_mode=PROVIDER_MODE_EXTERNAL,
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is False
    assert decision.reason == "phi_external_ai_blocked"
    assert decision.required_provider_mode == PROVIDER_MODE_LOCAL


def test_external_provider_blocked_for_confidential_document():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="confidential",
            external_ai_approved=True,
        ),
        provider_mode=PROVIDER_MODE_EXTERNAL,
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is False
    assert decision.reason == "confidential_external_ai_blocked"
    assert decision.required_provider_mode == PROVIDER_MODE_LOCAL


def test_local_provider_allowed_for_phi_document():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="confidential",
            contains_phi=True,
            external_ai_approved=False,
            requires_local_processing=True,
        ),
        provider_mode=PROVIDER_MODE_LOCAL,
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is True
    assert decision.reason == "local_provider_allowed"


def test_requires_local_processing_blocks_enterprise_provider():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="restricted",
            requires_local_processing=True,
        ),
        provider_mode=PROVIDER_MODE_ENTERPRISE,
        operation=OPERATION_EMBEDDING,
    )

    assert decision.allowed is False
    assert decision.reason == "local_processing_required"
    assert decision.required_provider_mode == PROVIDER_MODE_LOCAL


def test_unknown_classification_fails_closed():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="secret",
        ),
        provider_mode=PROVIDER_MODE_EXTERNAL,
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is False
    assert decision.reason == "unknown_classification"


def test_unknown_provider_mode_fails_closed():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="public",
        ),
        provider_mode="mystery",
        operation=OPERATION_ANSWER_GENERATION,
    )

    assert decision.allowed is False
    assert decision.reason == "unknown_provider_mode"


def test_unknown_operation_fails_closed():
    decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level="public",
        ),
        provider_mode=PROVIDER_MODE_EXTERNAL,
        operation="training",
    )

    assert decision.allowed is False
    assert decision.reason == "unknown_operation"
