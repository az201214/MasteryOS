from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.services.decision_pipeline import process_scenario_decision

router = APIRouter()


class ArmoredDecisionPayload(BaseModel):
    learner_id: int = 1
    branch_id: int
    time_spent_seconds: float = 12.5
    hints_used: str = ""
    cognitive_load_signal: str = "medium"
    reflection_text: Optional[str] = ""


@router.post("/{scenario_id}/decide-safe")
def submit_decision_with_armor(
    scenario_id: int,
    payload: ArmoredDecisionPayload,
    db: Session = Depends(get_db),
):
    result = process_scenario_decision(
        db=db,
        scenario_id=scenario_id,
        learner_id=payload.learner_id,
        branch_id=payload.branch_id,
        time_spent_seconds=payload.time_spent_seconds,
        hints_used=payload.hints_used,
        cognitive_load_signal=payload.cognitive_load_signal,
        reflection_text=payload.reflection_text,
        reflective_writing_score=88.0 if payload.reflection_text else None,
    )

    return {
        "consequence": result["consequence"],
        "is_optimal": result["is_optimal"],
        "socratic_prompt": result["socratic_prompt"],
        "diagnosis": result["diagnosis"],
        "tutoring_session_id": result["tutoring_session_id"],
        "tutor_turns": result["tutor_turns"],
        "sanitization_audit": result["sanitization_audit"],
        "mastery_status": {
            "attempts": result["mastery_status"]["attempts"],
            "success_rate": result["mastery_status"]["success_rate"],
            "mastery_achieved": result["mastery_status"]["mastery_achieved"],
        },
        "next_adaptation": result["next_adaptation"],
    }
