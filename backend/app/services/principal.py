from dataclasses import dataclass
from sqlalchemy.orm import Session
from typing import Literal

from app.models.user import User
from app.models.user_group import UserGroup
from app.services.clearance import allowed_classifications_for

AuthSource = Literal["demo_header", "local_jwt"]


@dataclass(frozen=True)
class TrustedPrincipal:
    user_id: int
    subject: str
    email: str
    role: str
    clearance_level: str
    allowed_classifications: tuple[str, ...]
    group_ids: tuple[int, ...]
    auth_source: AuthSource

    @property
    def is_demo_identity(self) -> bool:
        return self.auth_source == "demo_header"

def build_trusted_principal(
    *,
    user_id: int,
    subject: str,
    email: str,
    role: str,
    clearance_level: str,
    group_ids: tuple[int, ...],
    auth_source: AuthSource,
) -> TrustedPrincipal:
    normalized_clearance_level = clearance_level.strip().lower()

    allowed_classifications = tuple(
        allowed_classifications_for(normalized_clearance_level)
    )

    return TrustedPrincipal(
        user_id=user_id,
        subject=subject,
        email=email,
        role=role,
        clearance_level=normalized_clearance_level,
        allowed_classifications=allowed_classifications,
        group_ids=group_ids,
        auth_source=auth_source,
    )

def resolve_principal_from_user(
    db: Session,
    user: User,
    *,
    auth_source: AuthSource,
    subject: str,
) -> TrustedPrincipal:
    if not user.is_active:
        raise ValueError("User is inactive")

    user_groups = (
        db.query(UserGroup)
        .filter(UserGroup.user_id == user.id)
        .all()
    )

    group_ids = tuple(user_group.group_id for user_group in user_groups)

    return build_trusted_principal(
        user_id=user.id,
        subject=subject,
        email=user.email,
        role=user.role,
        clearance_level=user.clearance_level,
        group_ids=group_ids,
        auth_source=auth_source,
    )
