"""Add tutoring_sessions and tutoring_turns tables for P2 Socratic tutoring

Revision ID: 003_add_tutoring_sessions
Revises: 002_add_scenario_grounding
Create Date: 2026-12-24 13:10:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import func

revision = '003_add_tutoring_sessions'
down_revision = '002_add_scenario_grounding'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'tutoring_sessions',
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('learner_id', sa.Integer(), nullable=False),
        sa.Column('scenario_id', sa.Integer(), nullable=False),
        sa.Column('branch_id', sa.Integer(), nullable=False),
        sa.Column('learner_initial_answer', sa.Text(), nullable=True),
        sa.Column('diagnosed_correctness', sa.String(), nullable=False),
        sa.Column('diagnosed_misconception', sa.Text(), nullable=False),
        sa.Column('diagnosis_explanation', sa.Text(), nullable=False),
        sa.Column('diagnosis_confidence', sa.Numeric(5, 4), nullable=False),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=func.now(), onupdate=func.now()),
        sa.ForeignKeyConstraint(['branch_id'], ['decision_branches.branch_id']),
        sa.ForeignKeyConstraint(['learner_id'], ['users.user_id']),
        sa.ForeignKeyConstraint(['scenario_id'], ['scenarios.scenario_id']),
        sa.PrimaryKeyConstraint('session_id'),
    )
    op.create_index(op.f('ix_tutoring_sessions_session_id'), 'tutoring_sessions', ['session_id'], unique=False)

    op.create_table(
        'tutoring_turns',
        sa.Column('turn_id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('turn_index', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('targeted_hint', sa.Text(), nullable=True),
        sa.Column('scaffolding_level', sa.Integer(), nullable=True),
        sa.Column('learner_response_type', sa.String(), nullable=True),
        sa.Column('evidence_quote', sa.Text(), nullable=True),
        sa.Column('evidence_verified', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=func.now()),
        sa.ForeignKeyConstraint(['session_id'], ['tutoring_sessions.session_id']),
        sa.PrimaryKeyConstraint('turn_id'),
    )
    op.create_index(op.f('ix_tutoring_turns_turn_id'), 'tutoring_turns', ['turn_id'], unique=False)


def downgrade() -> None:
    op.drop_table('tutoring_turns')
    op.drop_table('tutoring_sessions')
