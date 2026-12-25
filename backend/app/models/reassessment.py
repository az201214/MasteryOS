from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.sql import func

from app.db.base import Base


class ReassessmentAttempt(Base):
    __tablename__ = "reassessment_attempts"

    reassessment_id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("tutoring_sessions.session_id"), nullable=False)
    learner_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    scenario_id = Column(Integer, ForeignKey("scenarios.scenario_id"), nullable=False)
    target_concept = Column(Text, nullable=False)
    new_context = Column(Text, nullable=False)
    new_question = Column(Text, nullable=False)
    expected_answer = Column(Text, nullable=False)
    expected_concept = Column(Text, nullable=False)
    status = Column(String, default="pending", nullable=False)  # "pending" | "evaluated"
    submission_idempotency_key = Column(String, unique=True, nullable=True)
    learner_answer = Column(Text, nullable=True)
    learner_reasoning = Column(Text, nullable=True)
    evaluation_outcome = Column(String, nullable=True)  # "demonstrated" | "partially_correct" | "uncertain" | "incorrect"
    misconception_corrected = Column(Boolean, nullable=True)
    conceptual_reasoning_valid = Column(Boolean, nullable=True)
    evaluation_explanation = Column(Text, nullable=True)
    ai_confidence = Column(Numeric(5, 4), nullable=True)
    evidence_quote = Column(Text, nullable=True)
    evidence_verified = Column(Integer, default=0)
    feedback_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    evaluated_at = Column(DateTime(timezone=True), nullable=True)
