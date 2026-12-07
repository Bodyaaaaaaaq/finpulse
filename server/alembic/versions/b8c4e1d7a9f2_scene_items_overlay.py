"""add scene_items.overlay (предмети, додані вручну, малюються поверх сцени)

Revision ID: b8c4e1d7a9f2
Revises: a3f1c9d2b7e4
Create Date: 2026-12-07 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8c4e1d7a9f2'
down_revision: Union[str, Sequence[str], None] = 'a3f1c9d2b7e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('scene_items', sa.Column('overlay', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('scene_items', 'overlay')
