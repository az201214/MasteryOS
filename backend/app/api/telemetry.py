from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.model_armor import model_armor
from app.db.base import get_db
from app.schemas.telemetry import CreatorEvidenceDashboard
from app.telemetry.aggregator import telemetry_aggregator
from app.telemetry.capture import telemetry

router = APIRouter()


class TelemetryEventPayload(BaseModel):
    learner_id: int
    scenario_id: int
    branch_id: int
    event_type: str = "interaction"  # pause | hint_click | decision | retry
    time_spent_seconds: float
    hints_used: Optional[str] = ""
    cognitive_load_signal: Optional[str] = "medium"
    reflection_text: Optional[str] = ""


@router.post("/event")
def record_event(payload: TelemetryEventPayload):
    sanitized, _ = model_armor.sanitize_dict(
        {
            "reflection_text": payload.reflection_text or "",
            "cognitive_load_signal": payload.cognitive_load_signal or "",
            "hints_used": payload.hints_used or "",
        },
        sensitive_keys=["reflection_text", "cognitive_load_signal", "hints_used"],
    )
    interaction = telemetry.log_interaction(
        {
            "learner_id": payload.learner_id,
            "scenario_id": payload.scenario_id,
            "branch_chosen": payload.branch_id,
            "accuracy": None,  # Passive telemetry events must not manufacture accuracy
            "time_spent_seconds": payload.time_spent_seconds,
            "hints_used": sanitized["hints_used"],
            "cognitive_load_signal": sanitized["cognitive_load_signal"],
            "reflection_text": sanitized["reflection_text"],
        }
    )
    return {"status": "recorded", "interaction_id": interaction.interaction_id}


@router.get("/creator-dashboard/{course_id}", response_model=CreatorEvidenceDashboard)
def get_creator_dashboard(course_id: int = 1, db: Session = Depends(get_db)):
    metrics = telemetry_aggregator.compute_course_metrics(course_id=course_id, db=db)
    if metrics is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return metrics
