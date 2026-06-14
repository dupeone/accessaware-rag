"""add document provider policy fields

Revision ID: b7c2d9e4f1a8
Revises: 7207978eab69
Create Date: 2026-06-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c2d9e4f1a8'
down_revision: Union[str, Sequence[str], None] = '7207978eab69'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'documents',
        sa.Column(
            'contains_phi',
            sa.Boolean(),
            server_default=sa.text('false'),
            nullable=False,
        ),
    )
    op.add_column(
        'documents',
        sa.Column(
            'external_ai_approved',
            sa.Boolean(),
            server_default=sa.text('true'),
            nullable=False,
        ),
    )
    op.add_column(
        'documents',
        sa.Column(
            'requires_local_processing',
            sa.Boolean(),
            server_default=sa.text('false'),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('documents', 'requires_local_processing')
    op.drop_column('documents', 'external_ai_approved')
    op.drop_column('documents', 'contains_phi')
