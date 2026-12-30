"""add deletion failed document status

Revision ID: c317215c80e6
Revises: 40fd5836d2de
Create Date: 2026-12-30 15:37:16.604014

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c317215c80e6'
down_revision: Union[str, Sequence[str], None] = '40fd5836d2de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "check_document_status", "documents", type_="check"
    )
    op.create_check_constraint(
        "check_document_status",
        "documents",
        "status IN ('uploaded', 'processing', 'ready', 'failed', 'deleting', 'deletion_failed')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "check_document_status", "documents", type_="check"
    )
    op.create_check_constraint(
        "check_document_status",
        "documents",
        "status IN ('uploaded', 'processing', 'ready', 'failed', 'deleting')",
    )
