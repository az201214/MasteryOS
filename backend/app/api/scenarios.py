from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel

from app.db.base import get_db
from app.core.user_api_key import get_request_gemini_api_key
from app.models.scenario import Scenario
from app.models.decision_branch import DecisionBranch
from app.schemas.scenario import ScenarioRead, ScenarioCreate
from app.services.decision_pipeline import (
    get_learning_state,
    get_tutoring_session_data,
    process_scenario_decision,
    process_tutoring_turn,
    start_reassessment,
    submit_reassessment,
)

router = APIRouter()

class DecisionPayload(BaseModel):
    learner_id: int = 1
    branch_id: int
    time_spent_seconds: float = 12.5
    hints_used: str = ""
    cognitive_load_signal: str = "medium"
    reflection_text: Optional[str] = ""

class ReflectionPayload(BaseModel):
    learner_id: int = 1
    reflection_text: str
    previous_branch_id: int
    session_id: Optional[int] = None


class ReassessmentStartPayload(BaseModel):
    learner_id: int = 1
    session_id: int


class ReassessmentSubmitPayload(BaseModel):
    learner_id: int = 1
    reassessment_id: int
    learner_answer: str
    learner_reasoning: str = ""
    idempotency_key: Optional[str] = None

@router.get("/", response_model=List[ScenarioRead])
def list_scenarios(db: Session = Depends(get_db)):
    scenarios = db.query(Scenario).all()
    results = []
    for s in scenarios:
        branches = db.query(DecisionBranch).filter(DecisionBranch.scenario_id == s.scenario_id).all()
        results.append({
            "scenario_id": s.scenario_id,
            "course_id": s.course_id,
            "context": s.context,
            "decision_point": s.decision_point,
            "scenario_type": s.scenario_type,
            "difficulty": s.difficulty if s.difficulty is not None else 2,
            "learning_material": s.learning_material,
            "created_at": s.created_at,
            "branches": branches
        })
    return results

@router.get("/{scenario_id}", response_model=ScenarioRead)
def get_scenario(scenario_id: int, db: Session = Depends(get_db)):
    scenario = db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    branches = db.query(DecisionBranch).filter(DecisionBranch.scenario_id == scenario_id).all()
    return {
        "scenario_id": scenario.scenario_id,
        "course_id": scenario.course_id,
        "context": scenario.context,
        "decision_point": scenario.decision_point,
        "scenario_type": scenario.scenario_type,
        "difficulty": scenario.difficulty if scenario.difficulty is not None else 2,
        "learning_material": scenario.learning_material,
        "created_at": scenario.created_at,
        "branches": branches
    }

@router.post("/{scenario_id}/decide")
def submit_decision(scenario_id: int, payload: DecisionPayload, db: Session = Depends(get_db)):
    return process_scenario_decision(
        db=db,
        scenario_id=scenario_id,
        learner_id=payload.learner_id,
        branch_id=payload.branch_id,
        time_spent_seconds=payload.time_spent_seconds,
        hints_used=payload.hints_used,
        cognitive_load_signal=payload.cognitive_load_signal,
        reflection_text=payload.reflection_text,
        reflective_writing_score=85.0 if payload.reflection_text else None,
    )

@router.post("/{scenario_id}/reflect")
def submit_reflection(scenario_id: int, payload: ReflectionPayload, db: Session = Depends(get_db)):
    return process_tutoring_turn(
        db=db,
        scenario_id=scenario_id,
        learner_id=payload.learner_id,
        reflection_text=payload.reflection_text,
        previous_branch_id=payload.previous_branch_id,
        session_id=payload.session_id,
    )


@router.get("/{scenario_id}/tutor-session/{session_id}")
def get_tutor_session(scenario_id: int, session_id: int, db: Session = Depends(get_db)):
    return get_tutoring_session_data(
        db=db,
        scenario_id=scenario_id,
        session_id=session_id,
    )


@router.post("/{scenario_id}/reassess/start")
def start_scenario_reassessment(
    scenario_id: int,
    payload: ReassessmentStartPayload,
    _api_key: None = Depends(get_request_gemini_api_key),
    _api_key: None = Depends(get_request_gemini_api_key),
    _api_key: None = Depends(get_request_gemini_api_key),
    db: Session = Depends(get_db),
):
    return start_reassessment(
        db=db,
        scenario_id=scenario_id,
        learner_id=payload.learner_id,
        session_id=payload.session_id,
    )


@router.post("/{scenario_id}/reassess/submit")
def submit_scenario_reassessment(
    scenario_id: int,
    payload: ReassessmentSubmitPayload,
    _api_key: None = Depends(get_request_gemini_api_key),
    db: Session = Depends(get_db),
):
    return submit_reassessment(
        db=db,
        scenario_id=scenario_id,
        learner_id=payload.learner_id,
        reassessment_id=payload.reassessment_id,
        learner_answer=payload.learner_answer,
        learner_reasoning=payload.learner_reasoning,
        idempotency_key=payload.idempotency_key,
    )


@router.get("/{scenario_id}/learning-state")
def read_learning_state(
    scenario_id: int,
    learner_id: int = 1,
    db: Session = Depends(get_db),
):
    return get_learning_state(
        db=db,
        scenario_id=scenario_id,
        learner_id=learner_id,
    )
