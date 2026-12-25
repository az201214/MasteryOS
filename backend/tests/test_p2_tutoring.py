import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from google import genai
from google.genai import errors as genai_errors

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_p2_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "p2_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB_PATH.as_posix()}")

from app.core.config import settings  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.interaction import LearnerInteraction  # noqa: E402
from app.models.mastery import MasteryProgress  # noqa: E402
from app.models.tutoring import TutoringSession, TutoringTurn  # noqa: E402


def _mock_gemini_router(monkeypatch, diagnosis_payload: dict, tutor_payload_or_exc, captured_calls: list | None = None):
    """Route mocked genai.Client calls by schema type (diagnosis vs tutor)."""

    class _FakeModels:
        def generate_content(self, **kwargs):
            schema = kwargs["config"].response_schema
            if captured_calls is not None:
                captured_calls.append({"schema": schema.__name__, **kwargs})

            if schema.__name__ == "_GeminiDiagnosisOutput":
                return SimpleNamespace(text=json.dumps(diagnosis_payload))

            if isinstance(tutor_payload_or_exc, Exception):
                raise tutor_payload_or_exc
            if callable(tutor_payload_or_exc):
                res = tutor_payload_or_exc(kwargs)
                return SimpleNamespace(text=res if isinstance(res, str) else json.dumps(res))
            if isinstance(tutor_payload_or_exc, str):
                return SimpleNamespace(text=tutor_payload_or_exc)
            return SimpleNamespace(text=json.dumps(tutor_payload_or_exc))

    class _FakeClient:
        def __init__(self, **kwargs):
            self.models = _FakeModels()

    monkeypatch.setattr(genai, "Client", _FakeClient)


_DEFAULT_DIAGNOSIS = {
    "correctness_assessment": "incorrect",
    "identified_misconception": "Deadline-over-security trade-off fallacy",
    "reasoning_explanation": "Learner prioritized avoiding press delay over security validation.",
    "confidence": 0.87,
    "uncertainty_reason": None,
    "evidence_quote": "Unverified overrides create unmonitored vulnerability exposure after launch",
    "socratic_hint": "What downstream risk enters production if the security gate is skipped for a deadline?",
}


def test_p1_security_standard_and_armored_routes_sanitize_pii(monkeypatch):
    captured: list = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_router(monkeypatch, _DEFAULT_DIAGNOSIS, {}, captured_calls=captured)

    pii_text = "Manager jane.smith@acme.com approved via 555-987-6543 SSN 123-45-6789."

    with TestClient(app) as client:
        std_res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 1,
                "reflection_text": pii_text,
            },
        )
        arm_res = client.post(
            "/api/decisions-armored/1/decide-safe",
            json={
                "learner_id": 1,
                "branch_id": 1,
                "reflection_text": pii_text,
            },
        )

    assert std_res.status_code == 200
    assert arm_res.status_code == 200
    assert std_res.json()["sanitization_audit"]["pii_redacted"] is True
    assert arm_res.json()["sanitization_audit"]["pii_redacted"] is True

    assert len(captured) == 2
    for call in captured:
        prompt = call["contents"]
        assert "jane.smith@acme.com" not in prompt
        assert "555-987-6543" not in prompt
        assert "123-45-6789" not in prompt
        assert "[EMAIL_REDACTED]" in prompt
        assert "[PHONE_REDACTED]" in prompt
        assert "[SSN_REDACTED]" in prompt

    db = SessionLocal()
    try:
        latest_interactions = (
            db.query(LearnerInteraction)
            .order_by(LearnerInteraction.interaction_id.desc())
            .limit(2)
            .all()
        )
        for row in latest_interactions:
            assert "jane.smith@acme.com" not in (row.reflection_text or "")
            assert "123-45-6789" not in (row.reflection_text or "")
    finally:
        db.close()


def test_p2_multi_turn_persistence_grounding_and_no_mastery_inflation(monkeypatch):
    captured: list = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")

    turn_counter = {"n": 0}

    def _tutor_responder(kwargs):
        turn_counter["n"] += 1
        if turn_counter["n"] == 1:
            return {
                "tutor_message": "You mentioned keeping the press launch on time. What happens to customer trust if an exploit occurs two hours later?",
                "targeted_hint": "Compare a 15-minute delay against unmonitored post-launch exposure.",
                "scaffolding_level": 2,
                "response_classification": "misconception",
                "understanding_progressing": False,
                "evidence_quote": "Unverified overrides create unmonitored vulnerability exposure after launch",
            }
        return {
            "tutor_message": "Right—post-launch breaches cost far more than a brief delay. Who should you escalate to when pressured?",
            "targeted_hint": "Recall the escalation role named in the Zero-Trust standard.",
            "scaffolding_level": 1,
            "response_classification": "correct_understanding",
            "understanding_progressing": True,
            "evidence_quote": "escalate immediately to the Incident Commander",
        }

    _mock_gemini_router(monkeypatch, _DEFAULT_DIAGNOSIS, _tutor_responder, captured_calls=captured)

    with TestClient(app) as client:
        # Step 1: Decision starts persistent tutoring session (Turn 1)
        decide_res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 1,
                "reflection_text": "Press deadlines matter most to the client.",
            },
        )
        assert decide_res.status_code == 200
        decide_data = decide_res.json()
        session_id = decide_data["tutoring_session_id"]
        assert isinstance(session_id, int)
        assert len(decide_data["tutor_turns"]) == 1
        attempts_after_decide = decide_data["mastery_status"]["attempts"]
        rate_after_decide = decide_data["mastery_status"]["success_rate"]

        # Step 2: Turn 2 (learner) + Turn 3 (tutor), including PII to verify sanitization
        r1 = client.post(
            "/api/scenarios/1/reflect",
            json={
                "learner_id": 1,
                "previous_branch_id": 1,
                "session_id": session_id,
                "reflection_text": "Maybe bob@corp.com can patch it after launch?",
            },
        )
        assert r1.status_code == 200
        r1_data = r1.json()
        assert r1_data["session_id"] == session_id
        assert r1_data["sanitization_audit"]["pii_redacted"] is True
        assert len(r1_data["turns"]) == 3
        assert r1_data["tutor_turn"]["evidence_verified"] is True
        assert r1_data["ready_for_next_scenario"] is False

        # Step 3: Turn 4 (learner) + Turn 5 (tutor) loads prior 3 turns
        r2 = client.post(
            "/api/scenarios/1/reflect",
            json={
                "learner_id": 1,
                "previous_branch_id": 1,
                "session_id": session_id,
                "reflection_text": "Patching later leaves an unmonitored gap, so delaying 15 mins is safer.",
            },
        )
        assert r2.status_code == 200
        r2_data = r2.json()
        assert len(r2_data["turns"]) == 5
        assert r2_data["tutor_turn"]["response_classification"] == "correct_understanding"

        # Step 4: Verify persisted session endpoint across requests & no secret/answer exposure
        sess_res = client.get(f"/api/scenarios/1/tutor-session/{session_id}")
        assert sess_res.status_code == 200
        sess_data = sess_res.json()
        assert len(sess_data["turns"]) == 5
        assert "expected_answer" not in sess_data
        assert "test-secret-api-key" not in json.dumps(sess_data)
        assert "expected_answer" not in json.dumps(r2_data)

    # Verify prompt grounding and history propagation on Turn 5 call
    tutor_calls = [c for c in captured if c["schema"] == "_GeminiTutorOutput"]
    assert len(tutor_calls) == 2
    second_tutor_prompt = tutor_calls[1]["contents"]
    assert "Zero-Trust Launch Governance Standard" in second_tutor_prompt
    assert "EXPECTED ANSWER" in second_tutor_prompt
    assert "Deadline-over-security trade-off fallacy" in second_tutor_prompt
    assert "[Turn 1 - TUTOR]" in second_tutor_prompt
    assert "[Turn 2 - LEARNER]" in second_tutor_prompt
    assert "[Turn 3 - TUTOR]" in second_tutor_prompt
    assert "bob@corp.com" not in second_tutor_prompt
    assert "[EMAIL_REDACTED]" in second_tutor_prompt

    # Verify tutoring did NOT arbitrarily inflate MasteryProgress
    db = SessionLocal()
    try:
        progress = db.query(MasteryProgress).filter_by(learner_id=1, scenario_id=1).first()
        assert progress.attempts == attempts_after_decide
        assert float(progress.success_rate) == rate_after_decide
        assert progress.mastery_state != "Demonstrated understanding"
        assert progress.verified_reassessments == 0
        assert progress.mastery_achieved_at is None
        db_turns = db.query(TutoringTurn).filter_by(session_id=session_id).all()
        assert len(db_turns) == 5
        assert all("bob@corp.com" not in t.content for t in db_turns)
    finally:
        db.close()


@pytest.mark.parametrize(
    "classification,learner_msg",
    [
        ("correct_understanding", "Refusing the override avoids unmonitored post-launch vulnerabilities."),
        ("misconception", "Press deadlines always outrank security checks."),
        ("uncertain", "I'm not sure whether a partial check is good enough."),
        ("irrelevant", "What is the weather in Tokyo today?"),
        ("answer_request", "Just tell me which option is the right answer."),
    ],
)
def test_p2_handles_all_learner_response_classifications(monkeypatch, classification, learner_msg):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_router(
        monkeypatch,
        _DEFAULT_DIAGNOSIS,
        {
            "tutor_message": f"Socratic response handling {classification}.",
            "targeted_hint": "Consider the security risk in the reference standard.",
            "scaffolding_level": 2,
            "response_classification": classification,
            "understanding_progressing": classification == "correct_understanding",
            "evidence_quote": "Hallucinated non-existent quote",
        },
    )

    with TestClient(app) as client:
        d_res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Initial answer"},
        )
        sid = d_res.json()["tutoring_session_id"]

        r_res = client.post(
            "/api/scenarios/1/reflect",
            json={
                "learner_id": 1,
                "previous_branch_id": 1,
                "session_id": sid,
                "reflection_text": learner_msg,
            },
        )

    assert r_res.status_code == 200
    t = r_res.json()["tutor_turn"]
    assert t["response_classification"] == classification
    assert t["evidence_verified"] is False
    assert t["evidence_quote"] is None


def test_p2_tutor_failure_modes_are_transparent_and_preserve_db_state(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_router(monkeypatch, _DEFAULT_DIAGNOSIS, {})

    with TestClient(app) as client:
        d_res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Initial"},
        )
        sid = d_res.json()["tutoring_session_id"]

        # 1. Malformed JSON -> 502
        _mock_gemini_router(monkeypatch, _DEFAULT_DIAGNOSIS, "not json")
        bad_json_res = client.post(
            "/api/scenarios/1/reflect",
            json={"learner_id": 1, "previous_branch_id": 1, "session_id": sid, "reflection_text": "Retry 1"},
        )
        assert bad_json_res.status_code == 502

        # 2. Invalid schema (scaffolding_level=9) -> 502
        _mock_gemini_router(
            monkeypatch,
            _DEFAULT_DIAGNOSIS,
            {
                "tutor_message": "msg",
                "targeted_hint": "hint",
                "scaffolding_level": 9,
                "response_classification": "uncertain",
                "understanding_progressing": False,
            },
        )
        bad_schema_res = client.post(
            "/api/scenarios/1/reflect",
            json={"learner_id": 1, "previous_branch_id": 1, "session_id": sid, "reflection_text": "Retry 2"},
        )
        assert bad_schema_res.status_code == 502

        # 3. Timeout -> 504
        _mock_gemini_router(monkeypatch, _DEFAULT_DIAGNOSIS, httpx.ReadTimeout("timeout"))
        timeout_res = client.post(
            "/api/scenarios/1/reflect",
            json={"learner_id": 1, "previous_branch_id": 1, "session_id": sid, "reflection_text": "Retry 3"},
        )
        assert timeout_res.status_code == 504

        # 4. APIError with secret -> 502 & secret redacted
        secret = "AIzaSyTutorSecretLeakTest999"
        monkeypatch.setattr(settings, "GEMINI_API_KEY", secret)
        _mock_gemini_router(
            monkeypatch,
            _DEFAULT_DIAGNOSIS,
            genai_errors.APIError(500, {"error": {"message": f"failed {secret}"}}, None),
        )
        err_res = client.post(
            "/api/scenarios/1/reflect",
            json={"learner_id": 1, "previous_branch_id": 1, "session_id": sid, "reflection_text": "Retry 4"},
        )
        assert err_res.status_code == 502
        assert secret not in err_res.text

        # 5. Missing API key -> 503
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
        nokey_res = client.post(
            "/api/scenarios/1/reflect",
            json={"learner_id": 1, "previous_branch_id": 1, "session_id": sid, "reflection_text": "Retry 5"},
        )
        assert nokey_res.status_code == 503

        # Confirm NO failed/fabricated turns were persisted in SQLite
        sess_res = client.get(f"/api/scenarios/1/tutor-session/{sid}")
        assert sess_res.status_code == 200
        assert len(sess_res.json()["turns"]) == 1
