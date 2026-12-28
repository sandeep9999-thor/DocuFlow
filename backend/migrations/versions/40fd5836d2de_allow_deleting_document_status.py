"""allow deleting document status

Revision ID: 40fd5836d2de
Revises: a9268c212c4a
Create Date: 2026-12-28 19:53:42.738281
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "40fd5836d2de"
down_revision: Union[str, Sequence[str], None] = "a9268c212c4a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow documents to enter the deleting state."""

    op.drop_constraint(
        "check_document_status",
        "documents",
        type_="check",
    )

    op.create_check_constraint(
        "check_document_status",
        "documents",
        "status IN ('uploaded', 'processing', 'ready', 'failed', 'deleting')",
    )


def downgrade() -> None:
    """Remove the deleting state from allowed document statuses."""

    op.drop_constraint(
        "check_document_status",
        "documents",
        type_="check",
    )

    op.create_check_constraint(
        "check_document_status",
        "documents",
        "status IN ('uploaded', 'processing', 'ready', 'failed')",
    )