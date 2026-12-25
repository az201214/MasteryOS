from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.schemas.decision import DecisionResult, DecisionSubmit
from app.services.decision_pipeline import process_scenario_decision

router = APIRouter()


@router.post("/{scenario_id}", response_model=DecisionResult, deprecated=True)
def submit_decision(scenario_id: int, payload: DecisionSubmit, db: Session = Depends(get_db)):
    """
    Legacy decision endpoint routed through the shared P1/P2/P3 pipeline
    so PII sanitization, Gemini diagnosis, tutoring session creation, and
    evidence-based mastery rules cannot be bypassed.
    """
    result = process_scenario_decision(
        db=db,
        scenario_id=scenario_id,
        learner_id=payload.learner_id,
        branch_id=payload.decision_branch_id,
        time_spent_seconds=payload.time_spent,
        hints_used=payload.hints_used,
        cognitive_load_signal=payload.cognitive_load_signal,
        reflection_text=payload.reflection_text,
    )

    return {
        "consequence": result["consequence"],
        "socratic_prompt": result["socratic_prompt"],
        "is_optimal": result["is_optimal"],
        "diagnosis": result["diagnosis"],
        "tutoring_session_id": result["tutoring_session_id"],
        "sanitization_audit": result["sanitization_audit"],
        "mastery_progress": result["mastery_status"],
    }
