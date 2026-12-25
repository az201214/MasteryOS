"""Add learning_material and expected_answer grounding columns to scenarios

Revision ID: 002_add_scenario_grounding
Revises: 001_initial_schema
Create Date: 2026-12-24 13:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '002_add_scenario_grounding'
down_revision = '001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('scenarios', sa.Column('learning_material', sa.Text(), nullable=True))
    op.add_column('scenarios', sa.Column('expected_answer', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('scenarios', 'expected_answer')
    op.drop_column('scenarios', 'learning_material')
