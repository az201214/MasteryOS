from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.sql import func

from app.db.base import Base


class TutoringSession(Base):
    __tablename__ = "tutoring_sessions"

    session_id = Column(Integer, primary_key=True, index=True)
    learner_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    scenario_id = Column(Integer, ForeignKey("scenarios.scenario_id"), nullable=False)
    branch_id = Column(Integer, ForeignKey("decision_branches.branch_id"), nullable=False)
    learner_initial_answer = Column(Text, default="")
    diagnosed_correctness = Column(String, nullable=False)
    diagnosed_misconception = Column(Text, nullable=False)
    diagnosis_explanation = Column(Text, nullable=False)
    diagnosis_confidence = Column(Numeric(5, 4), nullable=False)
    status = Column(String, default="active")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class TutoringTurn(Base):
    __tablename__ = "tutoring_turns"

    turn_id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("tutoring_sessions.session_id"), nullable=False)
    turn_index = Column(Integer, nullable=False)
    role = Column(String, nullable=False)  # "tutor" | "learner"
    content = Column(Text, nullable=False)
    targeted_hint = Column(Text, nullable=True)
    scaffolding_level = Column(Integer, nullable=True)
    learner_response_type = Column(String, nullable=True)
    evidence_quote = Column(Text, nullable=True)
    evidence_verified = Column(Integer, default=0)  # 0 or 1 for SQLite boolean compatibility
    created_at = Column(DateTime(timezone=True), server_default=func.now())
