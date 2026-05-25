from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DocumentAccessGrant(Base):
    __tablename__ = "document_access_grants"

    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL AND group_id IS NULL) OR "
            "(user_id IS NULL AND group_id IS NOT NULL)",
            name="ck_document_access_grants_exactly_one_subject",
        ),
        UniqueConstraint(
            "document_id",
            "user_id",
            "grant_type",
            name="uq_document_access_grants_document_id_user_id_grant_type",
        ),
        UniqueConstraint(
            "document_id",
            "group_id",
            "grant_type",
            name="uq_document_access_grants_document_id_group_id_grant_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    grant_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="read",
        server_default="read",
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
