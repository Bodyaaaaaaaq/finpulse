"""add users.is_admin (GD-6)

Revision ID: a6d3c1f0b2e4
Revises: 2f015af6708c
Create Date: 2026-12-01 14:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6d3c1f0b2e4'
down_revision: Union[str, Sequence[str], None] = '2f015af6708c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default=false: усі наявні користувачі стають звичайними (не адмінами)
    op.add_column('users', sa.Column('is_admin', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'is_admin')
