from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_access_grant import DocumentAccessGrant
from app.models.user import User
from app.models.user_group import UserGroup


CLASSIFICATION_ORDER = [
    "public",
    "internal",
    "restricted",
    "confidential",
]


def get_allowed_classifications(clearance_level: str) -> list[str]:
    clearance_level = clearance_level.strip().lower()

    if clearance_level not in CLASSIFICATION_ORDER:
        raise HTTPException(
            status_code=403,
            detail="User has invalid clearance level",
        )

    clearance_index = CLASSIFICATION_ORDER.index(clearance_level)

    return CLASSIFICATION_ORDER[: clearance_index + 1]


def get_user_group_ids(db: Session, user: User) -> list[int]:
    user_groups = (
        db.query(UserGroup)
        .filter(UserGroup.user_id == user.id)
        .all()
    )

    return [user_group.group_id for user_group in user_groups]


def apply_document_access_filters(query, db: Session, current_user: User):
    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    if current_user.clearance_level == "confidential":
        return query, allowed_classifications

    user_group_ids = get_user_group_ids(db, current_user)

    granted_document_ids = (
        db.query(DocumentAccessGrant.document_id)
        .filter(
            DocumentAccessGrant.grant_type == "read",
            or_(
                DocumentAccessGrant.user_id == current_user.id,
                DocumentAccessGrant.group_id.in_(user_group_ids),
            ),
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
