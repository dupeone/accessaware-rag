from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_access_grant import DocumentAccessGrant
from app.services.principal import TrustedPrincipal

def apply_document_access_filters_for_principal(
    query,
    db: Session,
    principal: TrustedPrincipal,
):
    allowed_classifications = list(principal.allowed_classifications)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    if principal.clearance_level == "confidential":
        return query, allowed_classifications

    grant_conditions = [DocumentAccessGrant.user_id == principal.user_id]

    if principal.group_ids:
        grant_conditions.append(
            DocumentAccessGrant.group_id.in_(list(principal.group_ids))
        )

    granted_document_ids = (
        db.query(DocumentAccessGrant.document_id)
        .filter(
            DocumentAccessGrant.grant_type == "read",
            or_(*grant_conditions),
        )
    )

    restricted_by_grants_document_ids = db.query(DocumentAccessGrant.document_id)

    query = query.filter(
        or_(
            ~Document.id.in_(restricted_by_grants_document_ids),
            Document.id.in_(granted_document_ids),
        )
    )

    return query, allowed_classifications

def can_principal_access_document(
    db: Session,
    document: Document,
    principal: TrustedPrincipal,
) -> bool:
    allowed_classifications = list(principal.allowed_classifications)

    if document.classification_level not in allowed_classifications:
        return False

    if principal.clearance_level == "confidential":
        return True

    document_has_read_grants = (
        db.query(DocumentAccessGrant.id)
        .filter(
            DocumentAccessGrant.document_id == document.id,
            DocumentAccessGrant.grant_type == "read",
        )
        .first()
        is not None
    )

    if not document_has_read_grants:
        return True

    grant_conditions = [DocumentAccessGrant.user_id == principal.user_id]

    if principal.group_ids:
        grant_conditions.append(
            DocumentAccessGrant.group_id.in_(list(principal.group_ids))
        )

    matching_read_grant = (
        db.query(DocumentAccessGrant.id)
        .filter(
            DocumentAccessGrant.document_id == document.id,
            DocumentAccessGrant.grant_type == "read",
            or_(*grant_conditions),
        )
        .first()
    )

    return matching_read_grant is not None

def get_principal_access_control_audit_details(principal: TrustedPrincipal) -> str:
    grant_filter_mode = (
        "confidential_bypass"
        if principal.clearance_level == "confidential"
        else "enforced"
    )

    user_group_ids_value = (
        ",".join(str(group_id) for group_id in principal.group_ids)
        if principal.group_ids
        else "none"
    )

    return (
        "access_control=classification_and_grants; "
        "classification_filter_applied=true; "
        "grant_filter_applied=true; "
        f"grant_filter_mode={grant_filter_mode}; "
        f"allowed_classifications={','.join(principal.allowed_classifications)}; "
        f"user_group_ids={user_group_ids_value}; "
        f"auth_source={principal.auth_source}; "
        f"is_demo_identity={str(principal.is_demo_identity).lower()}"
    )
