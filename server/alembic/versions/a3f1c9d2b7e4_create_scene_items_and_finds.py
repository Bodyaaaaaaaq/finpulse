"""create scene_items and scene_finds tables

Revision ID: a3f1c9d2b7e4
Revises: a6d3c1f0b2e4
Create Date: 2026-12-07 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3f1c9d2b7e4'
down_revision: Union[str, Sequence[str], None] = 'a6d3c1f0b2e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('scene_items',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scene', sa.String(length=50), server_default='world', nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('x', sa.Float(), nullable=False),
    sa.Column('y', sa.Float(), nullable=False),
    sa.Column('w', sa.Float(), nullable=False),
    sa.Column('h', sa.Float(), nullable=False),
    sa.Column('points', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_scene_items_category'), 'scene_items', ['category'], unique=False)
    op.create_index(op.f('ix_scene_items_scene'), 'scene_items', ['scene'], unique=False)
    op.create_table('scene_finds',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('item_id', sa.Uuid(), nullable=False),
    sa.Column('found_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['scene_items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'item_id', name='uq_scene_finds_user_item')
    )
    op.create_index(op.f('ix_scene_finds_user_id'), 'scene_finds', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_scene_finds_user_id'), table_name='scene_finds')
    op.drop_table('scene_finds')
    op.drop_index(op.f('ix_scene_items_scene'), table_name='scene_items')
    op.drop_index(op.f('ix_scene_items_category'), table_name='scene_items')
    op.drop_table('scene_items')
