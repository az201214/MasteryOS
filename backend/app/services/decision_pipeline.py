"""Shared grounded decision, PII sanitization, diagnosis, tutoring, and reassessment pipeline."""
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.agents.socratic_orchestrator import adapt_next_scenario, analyze_scenario
from app.core.model_armor import model_armor
from app.models.decision_branch import DecisionBranch
from app.models.mastery import MasteryProgress
from app.models.reassessment import ReassessmentAttempt
from app.models.scenario import Scenario
from app.models.tutoring import TutoringSession, TutoringTurn
from app.services.gemini_service import GeminiServiceError, gemini_diagnosis_service
from app.telemetry.capture import (
    MASTERY_DEMONSTRATED,
    MASTERY_NOT_ASSESSED,
    telemetry,
)

_SENSITIVE_DECISION_KEYS = ["reflection_text", "cognitive_load_signal", "hints_used"]
_NON_SUBSTANTIVE_CLASSIFICATIONS = {"irrelevant", "answer_request"}


def _resolve_expected_answer(db: Session, scenario: Scenario) -> str:
    if scenario.expected_answer:
        return scenario.expected_answer
    optimal_branch = (
        db.query(DecisionBranch)
        .filter(
            DecisionBranch.scenario_id == scenario.scenario_id,
            DecisionBranch.is_optimal.is_(True),
        )
        .first()
    )
    return optimal_branch.choice_text if optimal_branch else ""


def _serialize_turn(turn: TutoringTurn) -> Dict[str, Any]:
    return {
        "turn_id": turn.turn_id,
        "turn_index": turn.turn_index,
        "role": turn.role,
        "content": turn.content,
        "targeted_hint": turn.targeted_hint,
        "scaffolding_level": turn.scaffolding_level,
        "learner_response_type": turn.learner_response_type,
        "evidence_quote": turn.evidence_quote,
        "evidence_verified": bool(turn.evidence_verified),
    }


def _serialize_mastery_status(progress: Optional[MasteryProgress]) -> Dict[str, Any]:
    if not progress:
        return {
            "attempts": 0,
            "success_rate": 0.0,
            "mastery_state": MASTERY_NOT_ASSESSED,
            "reassessment_attempts_count": 0,
            "verified_reassessments": 0,
            "mastery_achieved": False,
            "mastery_achieved_at": None,
        }
    return {
        "attempts": progress.attempts or 0,
        "success_rate": float(progress.success_rate or 0.0),
        "mastery_state": progress.mastery_state or MASTERY_NOT_ASSESSED,
        "reassessment_attempts_count": progress.reassessment_attempts_count or 0,
        "verified_reassessments": progress.verified_reassessments or 0,
        "mastery_achieved": progress.mastery_state == MASTERY_DEMONSTRATED,
        "mastery_achieved_at": progress.mastery_achieved_at,
    }


def _serialize_reassessment(attempt: ReassessmentAttempt) -> Dict[str, Any]:
    """Serialize reassessment attempt WITHOUT ever exposing expected_answer."""
    return {
        "reassessment_id": attempt.reassessment_id,
        "session_id": attempt.session_id,
        "scenario_id": attempt.scenario_id,
        "target_concept": attempt.target_concept,
        "new_context": attempt.new_context,
        "new_question": attempt.new_question,
        "expected_concept": attempt.expected_concept,
        "status": attempt.status,
        "learner_answer": attempt.learner_answer,
        "learner_reasoning": attempt.learner_reasoning,
        "evaluation_outcome": attempt.evaluation_outcome,
        "misconception_corrected": attempt.misconception_corrected,
        "conceptual_reasoning_valid": attempt.conceptual_reasoning_valid,
        "evaluation_explanation": attempt.evaluation_explanation,
        "ai_confidence": float(attempt.ai_confidence) if attempt.ai_confidence is not None else None,
        "evidence_quote": attempt.evidence_quote,
        "evidence_verified": bool(attempt.evidence_verified),
        "feedback_message": attempt.feedback_message,
    }


def process_scenario_decision(
    *,
    db: Session,
    scenario_id: int,
    learner_id: int,
    branch_id: int,
    time_spent_seconds: float,
    hints_used: str,
    cognitive_load_signal: str,
    reflection_text: Optional[str],
    reflective_writing_score: Optional[float] = None,
) -> Dict[str, Any]:
    """Sanitize PII, diagnose misconception via Gemini, persist telemetry & tutoring session."""
    scenario = db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    branch = (
        db.query(DecisionBranch)
        .filter(
            DecisionBranch.branch_id == branch_id,
            DecisionBranch.scenario_id == scenario_id,
        )
        .first()
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Decision branch not found")

    sanitized_fields, audit_log = model_armor.sanitize_dict(
        {
            "reflection_text": reflection_text or "",
            "cognitive_load_signal": cognitive_load_signal or "",
            "hints_used": hints_used or "",
        },
        sensitive_keys=_SENSITIVE_DECISION_KEYS,
    )
    safe_reflection = sanitized_fields["reflection_text"]
    safe_signal = sanitized_fields["cognitive_load_signal"]
    safe_hints = sanitized_fields["hints_used"]

    question_text = f"{scenario.context}\n\nDecision Point: {scenario.decision_point}"
    learning_material = scenario.learning_material or scenario.context
    expected_answer = _resolve_expected_answer(db, scenario)

    try:
        diagnosis = gemini_diagnosis_service.diagnose_misconception(
            learning_material=learning_material,
            question=question_text,
            expected_answer=expected_answer,
            learner_choice=branch.choice_text,
            learner_reasoning=safe_reflection,
            is_optimal_choice=bool(branch.is_optimal),
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_message) from exc

    accuracy = 1 if branch.is_optimal else 0

    telemetry.log_interaction(
        {
            "learner_id": learner_id,
            "scenario_id": scenario_id,
            "branch_chosen": branch.branch_id,
            "accuracy": accuracy,
            "time_spent_seconds": time_spent_seconds,
            "hints_used": safe_hints,
            "cognitive_load_signal": safe_signal,
            "reflection_text": safe_reflection,
            "reflective_writing_score": reflective_writing_score,
        }
    )

    progress = telemetry.record_initial_attempt(learner_id, scenario_id, accuracy)

    initial_answer_summary = branch.choice_text
    if safe_reflection.strip():
        initial_answer_summary = f"{branch.choice_text}\nReasoning: {safe_reflection.strip()}"

    tutor_session = TutoringSession(
        learner_id=learner_id,
        scenario_id=scenario_id,
        branch_id=branch.branch_id,
        learner_initial_answer=initial_answer_summary,
        diagnosed_correctness=diagnosis.correctness_assessment,
        diagnosed_misconception=diagnosis.identified_misconception,
        diagnosis_explanation=diagnosis.reasoning_explanation,
        diagnosis_confidence=diagnosis.confidence,
        status="active",
    )
    db.add(tutor_session)
    db.commit()
    db.refresh(tutor_session)

    initial_turn = TutoringTurn(
        session_id=tutor_session.session_id,
        turn_index=1,
        role="tutor",
        content=diagnosis.socratic_hint,
        targeted_hint=diagnosis.socratic_hint,
        scaffolding_level=1,
        evidence_quote=diagnosis.evidence_quote,
        evidence_verified=1 if diagnosis.evidence_verified else 0,
    )
    db.add(initial_turn)
    db.commit()
    db.refresh(initial_turn)

    scaffolding = analyze_scenario(
        scenario.context,
        f"Attempts: {progress.attempts}, SuccessRate: {progress.success_rate}",
    )
    actual_difficulty = scenario.difficulty if scenario.difficulty is not None else 2
    next_adapt = adapt_next_scenario(
        current_difficulty=actual_difficulty,
        success_rate=float(progress.success_rate or 0),
    )

    return {
        "consequence": branch.consequence,
        "is_optimal": branch.is_optimal,
        "socratic_prompt": diagnosis.socratic_hint,
        "target_concept": diagnosis.identified_misconception,
        "diagnosis": diagnosis.model_dump(),
        "tutoring_session_id": tutor_session.session_id,
        "tutor_turns": [_serialize_turn(initial_turn)],
        "reassessment_unlocked": False,
        "sanitization_audit": {
            "pii_redacted": bool(audit_log),
            "redacted_fields": audit_log,
            "armor_status": "active",
        },
        "scaffolding": scaffolding,
        "mastery_status": _serialize_mastery_status(progress),
        "next_adaptation": next_adapt,
    }


def process_tutoring_turn(
    *,
    db: Session,
    scenario_id: int,
    learner_id: int,
    reflection_text: str,
    previous_branch_id: int,
    session_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Sanitize learner reply, load persisted tutoring history, invoke Gemini tutor, and unlock reassessment."""
    scenario = db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    if session_id is not None:
        session = (
            db.query(TutoringSession)
            .filter(
                TutoringSession.session_id == session_id,
                TutoringSession.scenario_id == scenario_id,
                TutoringSession.learner_id == learner_id,
            )
            .first()
        )
    else:
        session = (
            db.query(TutoringSession)
            .filter(
                TutoringSession.scenario_id == scenario_id,
                TutoringSession.learner_id == learner_id,
                TutoringSession.branch_id == previous_branch_id,
            )
            .order_by(TutoringSession.session_id.desc())
            .first()
        )

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Tutoring session not found. Submit a scenario decision first.",
        )

    sanitized_message, redactions = model_armor.sanitize_text(reflection_text or "")
    if not sanitized_message.strip():
        raise HTTPException(status_code=422, detail="Reflection text must not be empty.")

    prior_turns: List[TutoringTurn] = (
        db.query(TutoringTurn)
        .filter(TutoringTurn.session_id == session.session_id)
        .order_by(TutoringTurn.turn_index.asc())
        .all()
    )

    question_text = f"{scenario.context}\n\nDecision Point: {scenario.decision_point}"
    learning_material = scenario.learning_material or scenario.context
    expected_answer = _resolve_expected_answer(db, scenario)

    try:
        tutor_reply = gemini_diagnosis_service.generate_socratic_turn(
            learning_material=learning_material,
            question=question_text,
            expected_answer=expected_answer,
            learner_initial_answer=session.learner_initial_answer or "",
            diagnosed_correctness=session.diagnosed_correctness,
            diagnosed_misconception=session.diagnosed_misconception,
            diagnosis_explanation=session.diagnosis_explanation,
            previous_turns=[{"role": t.role, "content": t.content} for t in prior_turns],
            latest_learner_message=sanitized_message,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_message) from exc

    next_index = (prior_turns[-1].turn_index + 1) if prior_turns else 1

    learner_turn = TutoringTurn(
        session_id=session.session_id,
        turn_index=next_index,
        role="learner",
        content=sanitized_message,
        learner_response_type=tutor_reply.response_classification,
    )
    tutor_turn = TutoringTurn(
        session_id=session.session_id,
        turn_index=next_index + 1,
        role="tutor",
        content=tutor_reply.tutor_message,
        targeted_hint=tutor_reply.targeted_hint,
        scaffolding_level=tutor_reply.scaffolding_level,
        learner_response_type=tutor_reply.response_classification,
        evidence_quote=tutor_reply.evidence_quote,
        evidence_verified=1 if tutor_reply.evidence_verified else 0,
    )

    db.add(learner_turn)
    db.add(tutor_turn)

    # Determine whether tutoring has reached reassessment unlock state
    prior_substantive = sum(
        1
        for t in prior_turns
        if t.role == "learner" and t.learner_response_type not in _NON_SUBSTANTIVE_CLASSIFICATIONS
    )
    current_is_substantive = tutor_reply.response_classification not in _NON_SUBSTANTIVE_CLASSIFICATIONS
    substantive_count = prior_substantive + (1 if current_is_substantive else 0)

    unlock_ready = current_is_substantive and (
        tutor_reply.understanding_progressing
        or tutor_reply.response_classification == "correct_understanding"
        or substantive_count >= 2
    )

    if session.status == "active" and unlock_ready:
        session.status = "ready_for_reassessment"
        db.commit()
        progress = telemetry.mark_reassessment_required(learner_id, scenario_id)
    else:
        db.commit()
        progress = (
            db.query(MasteryProgress)
            .filter_by(learner_id=learner_id, scenario_id=scenario_id)
            .first()
        )

    db.refresh(learner_turn)
    db.refresh(tutor_turn)
    db.refresh(session)

    all_turns = prior_turns + [learner_turn, tutor_turn]
    reassessment_unlocked = session.status in ("ready_for_reassessment", "completed")

    return {
        "status": "reflection_recorded",
        "session_id": session.session_id,
        "session_status": session.status,
        "turn_number": tutor_turn.turn_index,
        "socratic_feedback": tutor_turn.content,
        "tutor_turn": {
            **tutor_reply.model_dump(),
            "turn_index": tutor_turn.turn_index,
        },
        "turns": [_serialize_turn(t) for t in all_turns],
        "sanitization_audit": {
            "pii_redacted": bool(redactions),
            "redacted_categories": redactions,
        },
        "concept_reinforced": session.diagnosed_misconception,
        "reassessment_unlocked": reassessment_unlocked,
        "mastery_status": _serialize_mastery_status(progress),
        "ready_for_next_scenario": False,
    }


def start_reassessment(
    *,
    db: Session,
    scenario_id: int,
    learner_id: int,
    session_id: int,
) -> Dict[str, Any]:
    """Unlock check + generate and persist a genuinely different reassessment question."""
    scenario = db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    session = (
        db.query(TutoringSession)
        .filter(
            TutoringSession.session_id == session_id,
            TutoringSession.scenario_id == scenario_id,
            TutoringSession.learner_id == learner_id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Tutoring session not found")

    if session.status == "active":
        raise HTTPException(
            status_code=403,
            detail="Complete at least one substantive Socratic tutoring turn to unlock reassessment.",
        )

    # Idempotent: return existing pending reassessment if learner reloads or clicks twice
    pending = (
        db.query(ReassessmentAttempt)
        .filter(
            ReassessmentAttempt.session_id == session.session_id,
            ReassessmentAttempt.status == "pending",
        )
        .order_by(ReassessmentAttempt.reassessment_id.desc())
        .first()
    )
    if pending:
        progress = (
            db.query(MasteryProgress)
            .filter_by(learner_id=learner_id, scenario_id=scenario_id)
            .first()
        )
        return {
            **_serialize_reassessment(pending),
            "mastery_status": _serialize_mastery_status(progress),
        }

    prior_attempts = (
        db.query(ReassessmentAttempt)
        .filter(
            ReassessmentAttempt.learner_id == learner_id,
            ReassessmentAttempt.scenario_id == scenario_id,
        )
        .all()
    )
    prior_questions = [f"{a.new_context} {a.new_question}" for a in prior_attempts]

    learning_material = scenario.learning_material or scenario.context
    expected_answer = _resolve_expected_answer(db, scenario)

    try:
        generated = gemini_diagnosis_service.generate_reassessment_question(
            learning_material=learning_material,
            original_context=scenario.context,
            original_question=scenario.decision_point,
            expected_answer=expected_answer,
            target_concept=session.diagnosed_misconception,
            prior_questions=prior_questions,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_message) from exc

    attempt = ReassessmentAttempt(
        session_id=session.session_id,
        learner_id=learner_id,
        scenario_id=scenario_id,
        target_concept=session.diagnosed_misconception,
        new_context=generated.new_context,
        new_question=generated.new_question,
        expected_answer=generated.expected_answer,
        expected_concept=generated.expected_concept,
        status="pending",
        evidence_quote=generated.evidence_quote,
        evidence_verified=1 if generated.evidence_verified else 0,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    progress = (
        db.query(MasteryProgress)
        .filter_by(learner_id=learner_id, scenario_id=scenario_id)
        .first()
    )
    return {
        **_serialize_reassessment(attempt),
        "conceptual_equivalence_rationale": generated.conceptual_equivalence_rationale,
        "mastery_status": _serialize_mastery_status(progress),
    }


def submit_reassessment(
    *,
    db: Session,
    scenario_id: int,
    learner_id: int,
    reassessment_id: int,
    learner_answer: str,
    learner_reasoning: str,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate reassessment via Gemini, protect against duplicate submissions, and update mastery state."""
    scenario = db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    if idempotency_key:
        existing_by_key = (
            db.query(ReassessmentAttempt)
            .filter(
                ReassessmentAttempt.submission_idempotency_key == idempotency_key,
                ReassessmentAttempt.scenario_id == scenario_id,
                ReassessmentAttempt.learner_id == learner_id,
            )
            .first()
        )
        if existing_by_key and existing_by_key.status == "evaluated":
            progress = (
                db.query(MasteryProgress)
                .filter_by(learner_id=learner_id, scenario_id=scenario_id)
                .first()
            )
            return {
                **_serialize_reassessment(existing_by_key),
                "duplicate_submission": True,
                "mastery_status": _serialize_mastery_status(progress),
            }

    attempt = (
        db.query(ReassessmentAttempt)
        .filter(
            ReassessmentAttempt.reassessment_id == reassessment_id,
            ReassessmentAttempt.scenario_id == scenario_id,
            ReassessmentAttempt.learner_id == learner_id,
        )
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Reassessment attempt not found")

    # Duplicate-submission protection if already evaluated
    if attempt.status == "evaluated":
        progress = (
            db.query(MasteryProgress)
            .filter_by(learner_id=learner_id, scenario_id=scenario_id)
            .first()
        )
        return {
            **_serialize_reassessment(attempt),
            "duplicate_submission": True,
            "mastery_status": _serialize_mastery_status(progress),
        }

    safe_answer, ans_redactions = model_armor.sanitize_text(learner_answer or "")
    safe_reasoning, rsn_redactions = model_armor.sanitize_text(learner_reasoning or "")
    if not safe_answer.strip() or not safe_reasoning.strip():
        raise HTTPException(
            status_code=422,
            detail="Both reassessment answer and conceptual reasoning are required.",
        )

    session = (
        db.query(TutoringSession)
        .filter(TutoringSession.session_id == attempt.session_id)
        .first()
    )
    learning_material = scenario.learning_material or scenario.context

    try:
        eval_res = gemini_diagnosis_service.evaluate_reassessment(
            learning_material=learning_material,
            new_context=attempt.new_context,
            new_question=attempt.new_question,
            expected_answer=attempt.expected_answer,
            expected_concept=attempt.expected_concept,
            original_misconception=session.diagnosed_misconception if session else attempt.target_concept,
            learner_answer=safe_answer,
            learner_reasoning=safe_reasoning,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_message) from exc

    outcome = eval_res.evaluation_outcome
    reasoning_valid = bool(eval_res.conceptual_reasoning_valid)
    misconception_corrected = bool(eval_res.misconception_corrected)
    evidence_verified = bool(eval_res.evidence_verified)
    feedback_message = eval_res.feedback_message

    # Actual mastery criteria: valid conceptual reasoning, misconception corrected, and verified material evidence
    if outcome == "demonstrated" and (
        not reasoning_valid or not misconception_corrected or not evidence_verified
    ):
        outcome = "partially_correct"
        reasoning_valid = False
        feedback_message = (
            f"{feedback_message} (Verified conceptual reasoning grounded in the learning material is required to establish mastery.)"
        )

    demonstrated = (
        outcome == "demonstrated"
        and reasoning_valid
        and misconception_corrected
        and evidence_verified
    )

    attempt.status = "evaluated"
    attempt.submission_idempotency_key = idempotency_key
    attempt.learner_answer = safe_answer
    attempt.learner_reasoning = safe_reasoning
    attempt.evaluation_outcome = outcome
    attempt.misconception_corrected = misconception_corrected
    attempt.conceptual_reasoning_valid = reasoning_valid
    attempt.evaluation_explanation = eval_res.evaluation_explanation
    attempt.ai_confidence = eval_res.ai_confidence
    attempt.evidence_quote = eval_res.evidence_quote
    attempt.evidence_verified = 1 if eval_res.evidence_verified else 0
    attempt.feedback_message = feedback_message
    attempt.evaluated_at = func.now()

    if session and demonstrated:
        session.status = "completed"

    db.commit()
    db.refresh(attempt)

    progress = telemetry.record_reassessment_outcome(
        learner_id,
        scenario_id,
        demonstrated=demonstrated,
    )

    return {
        **_serialize_reassessment(attempt),
        "duplicate_submission": False,
        "sanitization_audit": {
            "pii_redacted": bool(ans_redactions or rsn_redactions),
            "redacted_categories": sorted(set(ans_redactions + rsn_redactions)),
        },
        "mastery_status": _serialize_mastery_status(progress),
    }


def get_tutoring_session_data(
    *,
    db: Session,
    scenario_id: int,
    session_id: int,
) -> Dict[str, Any]:
    session = (
        db.query(TutoringSession)
        .filter(
            TutoringSession.session_id == session_id,
            TutoringSession.scenario_id == scenario_id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Tutoring session not found")

    turns = (
        db.query(TutoringTurn)
        .filter(TutoringTurn.session_id == session.session_id)
        .order_by(TutoringTurn.turn_index.asc())
        .all()
    )
    return {
        "session_id": session.session_id,
        "learner_id": session.learner_id,
        "scenario_id": session.scenario_id,
        "branch_id": session.branch_id,
        "diagnosed_correctness": session.diagnosed_correctness,
        "diagnosed_misconception": session.diagnosed_misconception,
        "diagnosis_confidence": float(session.diagnosis_confidence),
        "status": session.status,
        "reassessment_unlocked": session.status in ("ready_for_reassessment", "completed"),
        "turns": [_serialize_turn(t) for t in turns],
    }


def get_learning_state(
    *,
    db: Session,
    scenario_id: int,
    learner_id: int,
) -> Dict[str, Any]:
    """Restore persisted scenario mastery, tutoring session, turns, and latest reassessment."""
    scenario = db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    progress = (
        db.query(MasteryProgress)
        .filter_by(learner_id=learner_id, scenario_id=scenario_id)
        .first()
    )

    session = (
        db.query(TutoringSession)
        .filter_by(learner_id=learner_id, scenario_id=scenario_id)
        .order_by(TutoringSession.session_id.desc())
        .first()
    )

    session_data = None
    reassessment_data = None
    if session:
        turns = (
            db.query(TutoringTurn)
            .filter(TutoringTurn.session_id == session.session_id)
            .order_by(TutoringTurn.turn_index.asc())
            .all()
        )
        branch = db.query(DecisionBranch).filter_by(branch_id=session.branch_id).first()
        session_data = {
            "session_id": session.session_id,
            "branch_id": session.branch_id,
            "consequence": branch.consequence if branch else "",
            "is_optimal": branch.is_optimal if branch else False,
            "status": session.status,
            "reassessment_unlocked": session.status in ("ready_for_reassessment", "completed"),
            "diagnosis": {
                "correctness_assessment": session.diagnosed_correctness,
                "identified_misconception": session.diagnosed_misconception,
                "reasoning_explanation": session.diagnosis_explanation,
                "confidence": float(session.diagnosis_confidence),
                "socratic_hint": turns[0].content if turns else "",
            },
            "turns": [_serialize_turn(t) for t in turns],
        }

        latest_reassessment = (
            db.query(ReassessmentAttempt)
            .filter_by(session_id=session.session_id)
            .order_by(ReassessmentAttempt.reassessment_id.desc())
            .first()
        )
        if latest_reassessment:
            reassessment_data = _serialize_reassessment(latest_reassessment)

    return {
        "scenario_id": scenario_id,
        "learner_id": learner_id,
        "mastery_status": _serialize_mastery_status(progress),
        "tutoring_session": session_data,
        "reassessment": reassessment_data,
    }
