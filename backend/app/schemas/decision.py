from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


MasteryStateLiteral = Literal[
    "Not assessed",
    "Developing",
    "Reassessment required",
    "Demonstrated understanding",
]


class MisconceptionDiagnosis(BaseModel):
    """Strict validated schema for grounded Gemini misconception diagnosis."""

    model_config = ConfigDict(extra="forbid")

    correctness_assessment: Literal["correct", "incorrect", "uncertain"]
    identified_misconception: str = Field(..., min_length=1, max_length=300)
    reasoning_explanation: str = Field(..., min_length=1, max_length=1000)
    confidence: float = Field(..., ge=0.0, le=1.0, allow_inf_nan=False)
    uncertainty_reason: Optional[str] = Field(default=None, max_length=400)
    evidence_quote: Optional[str] = Field(default=None, max_length=400)
    evidence_verified: bool = False
    socratic_hint: str = Field(..., min_length=1, max_length=600)


class SocraticTutorResponse(BaseModel):
    """Strict validated schema for grounded multi-turn Socratic tutor turns."""

    model_config = ConfigDict(extra="forbid")

    tutor_message: str = Field(..., min_length=1, max_length=1200)
    targeted_hint: str = Field(..., min_length=1, max_length=500)
    scaffolding_level: int = Field(..., ge=1, le=3)
    response_classification: Literal[
        "correct_understanding",
        "misconception",
        "uncertain",
        "irrelevant",
        "answer_request",
    ]
    understanding_progressing: bool
    evidence_quote: Optional[str] = Field(default=None, max_length=400)
    evidence_verified: bool = False


class GeneratedReassessment(BaseModel):
    """Strict validated schema for a distinct, conceptually aligned reassessment question."""

    model_config = ConfigDict(extra="forbid")

    new_context: str = Field(..., min_length=20, max_length=1200)
    new_question: str = Field(..., min_length=15, max_length=600)
    expected_answer: str = Field(..., min_length=15, max_length=1000)
    expected_concept: str = Field(..., min_length=5, max_length=300)
    preserves_learning_objective: bool = True
    conceptual_equivalence_rationale: str = Field(..., min_length=10, max_length=600)
    evidence_quote: Optional[str] = Field(default=None, max_length=400)
    evidence_verified: bool = False


class ReassessmentEvaluation(BaseModel):
    """Strict validated schema for evaluating a learner's reassessment answer."""

    model_config = ConfigDict(extra="forbid")

    evaluation_outcome: Literal[
        "demonstrated",
        "partially_correct",
        "uncertain",
        "incorrect",
    ]
    misconception_corrected: bool
    conceptual_reasoning_valid: bool
    evaluation_explanation: str = Field(..., min_length=1, max_length=1000)
    ai_confidence: float = Field(..., ge=0.0, le=1.0, allow_inf_nan=False)
    evidence_quote: Optional[str] = Field(default=None, max_length=400)
    evidence_verified: bool = False
    feedback_message: str = Field(..., min_length=1, max_length=800)


class DecisionSubmit(BaseModel):
    decision_branch_id: int
    reflection_text: Optional[str] = None
    time_spent: float = 0.0
    hints_used: str = ""
    cognitive_load_signal: str = ""
    learner_id: int = 1


class DecisionResult(BaseModel):
    consequence: str
    socratic_prompt: str
    is_optimal: bool
    diagnosis: MisconceptionDiagnosis
    tutoring_session_id: int
    sanitization_audit: dict
    mastery_progress: dict
