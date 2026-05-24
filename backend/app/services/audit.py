from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent


@dataclass
class AuditEventCreate:
    event_type: str
    status: str = "success"
    user_email: Optional[str] = None
    user_id: Optional[int] = None
    route: Optional[str] = None
    details: Optional[str] = None


def write_audit_event(
    db: Session,
    event: AuditEventCreate,
) -> AuditEvent:
    audit_event = AuditEvent(
        event_type=event.event_type,
        status=event.status,
        user_email=event.user_email,
        user_id=event.user_id,
        route=event.route,
        details=event.details,
    )

    db.add(audit_event)
    db.commit()
    db.refresh(audit_event)

    return audit_event
