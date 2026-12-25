"""Add reassessment_attempts and evidence-based mastery state columns

Revision ID: 004_add_reassessment_and_mastery_state
Revises: 003_add_tutoring_sessions
Create Date: 2026-12-24 14:15:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import func

revision = '004_add_reassessment_and_mastery_state'
down_revision = '003_add_tutoring_sessions'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'mastery_progress',
        sa.Column('mastery_state', sa.String(), nullable=False, server_default='Not assessed'),
    )
    op.add_column(
        'mastery_progress',
        sa.Column('reassessment_attempts_count', sa.Integer(), nullable=False, server_default='0'),
    )
    op.add_column(
        'mastery_progress',
        sa.Column('verified_reassessments', sa.Integer(), nullable=False, server_default='0'),
    )

    op.create_table(
        'reassessment_attempts',
        sa.Column('reassessment_id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('learner_id', sa.Integer(), nullable=False),
        sa.Column('scenario_id', sa.Integer(), nullable=False),
        sa.Column('target_concept', sa.Text(), nullable=False),
        sa.Column('new_context', sa.Text(), nullable=False),
        sa.Column('new_question', sa.Text(), nullable=False),
        sa.Column('expected_answer', sa.Text(), nullable=False),
        sa.Column('expected_concept', sa.Text(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('submission_idempotency_key', sa.String(), nullable=True),
        sa.Column('learner_answer', sa.Text(), nullable=True),
        sa.Column('learner_reasoning', sa.Text(), nullable=True),
        sa.Column('evaluation_outcome', sa.String(), nullable=True),
        sa.Column('misconception_corrected', sa.Boolean(), nullable=True),
        sa.Column('conceptual_reasoning_valid', sa.Boolean(), nullable=True),
        sa.Column('evaluation_explanation', sa.Text(), nullable=True),
        sa.Column('ai_confidence', sa.Numeric(5, 4), nullable=True),
        sa.Column('evidence_quote', sa.Text(), nullable=True),
        sa.Column('evidence_verified', sa.Integer(), nullable=True),
        sa.Column('feedback_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=func.now()),
        sa.Column('evaluated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['learner_id'], ['users.user_id']),
        sa.ForeignKeyConstraint(['scenario_id'], ['scenarios.scenario_id']),
        sa.ForeignKeyConstraint(['session_id'], ['tutoring_sessions.session_id']),
        sa.PrimaryKeyConstraint('reassessment_id'),
        sa.UniqueConstraint('submission_idempotency_key'),
    )
    op.create_index(op.f('ix_reassessment_attempts_reassessment_id'), 'reassessment_attempts', ['reassessment_id'], unique=False)


def downgrade() -> None:
    op.drop_table('reassessment_attempts')
    op.drop_column('mastery_progress', 'verified_reassessments')
    op.drop_column('mastery_progress', 'reassessment_attempts_count')
    op.drop_column('mastery_progress', 'mastery_state')
