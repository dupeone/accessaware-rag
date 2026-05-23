"""add document classification level

Revision ID: e36e4f3a7d46
Revises: fabd91395213
Create Date: 2026-05-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e36e4f3a7d46"
down_revision: Union[str, Sequence[str], None] = "fabd91395213"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "documents",
        sa.Column(
            "classification_level",
            sa.String(length=50),
            server_default="internal",
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_documents_classification_level"),
        "documents",
        ["classification_level"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_documents_classification_level"),
        table_name="documents",
    )
    op.drop_column("documents", "classification_level")
    