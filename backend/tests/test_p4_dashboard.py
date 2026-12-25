import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from google import genai

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_p4_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "p4_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB_PATH.as_posix()}")

from app.core.config import settings  # noqa: E402
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.main import app, seed_database  # noqa: E402
from app.models.interaction import LearnerInteraction  # noqa: E402
from app.models.reassessment import ReassessmentAttempt  # noqa: E402
from app.models.user import User  # noqa: E402


def _reset_clean_db():
    Base.metadata.drop_all(bind=engine)
    seed_database()


def _mock_p4_gemini(monkeypatch):
    class _FakeModels:
        def generate_content(self, **kwargs):
            schema_name = kwargs["config"].response_schema.__name__
            if schema_name == "_GeminiDiagnosisOutput":
                return SimpleNamespace(
                    text=json.dumps(
                        {
                            "correctness_assessment": "incorrect",
                            "identified_misconception": "Deadline-over-security trade-off fallacy",
                            "reasoning_explanation": "Learner prioritized speed over security gates.",
                            "confidence": 0.86,
                            "uncertainty_reason": None,
                            "evidence_quote": "Mandatory security validation gates may never be bypassed",
                            "socratic_hint": "What exposure remains if mandatory gates are bypassed?",
                        }
                    )
                )
            if schema_name == "_GeminiTutorOutput":
                return SimpleNamespace(
                    text=json.dumps(
                        {
                            "tutor_message": "Exactly—unmonitored exposure persists. Let us verify in a new domain.",
                            "targeted_hint": "Keep zero-trust checks active under pressure.",
                            "scaffolding_level": 1,
                            "response_classification": "correct_understanding",
                            "understanding_progressing": True,
                            "evidence_quote": "Mandatory security validation gates may never be bypassed",
                        }
                    )
                )
            if schema_name == "_GeminiReassessmentQuestionOutput":
                return SimpleNamespace(
                    text=json.dumps(
                        {
                            "new_context": "During a hospital database migration, the director asks to skip security validation gates for early portal reopening.",
                            "new_question": "How should you respond to the request to bypass security validation before reopening access?",
                            "expected_answer": "Refuse to bypass mandatory security validation gates and escalate to the Incident Commander.",
                            "expected_concept": "Mandatory security validation gates may never be bypassed",
                            "preserves_learning_objective": True,
                            "conceptual_equivalence_rationale": "Transfers zero-trust gate refusal from product launch to healthcare database migration.",
                            "evidence_quote": "Mandatory security validation gates may never be bypassed",
                        }
                    )
                )
            return SimpleNamespace(
                text=json.dumps(
                    {
                        "evaluation_outcome": "demonstrated",
                        "misconception_corrected": True,
                        "conceptual_reasoning_valid": True,
                        "evaluation_explanation": "Learner correctly applied zero-trust validation rules.",
                        "ai_confidence": 0.9,
                        "evidence_quote": "Mandatory security validation gates may never be bypassed",
                        "feedback_message": "Understanding demonstrated.",
                    }
                )
            )

    class _FakeClient:
        def __init__(self, **kwargs):
            self.models = _FakeModels()

    monkeypatch.setattr(genai, "Client", _FakeClient)


def test_p4_empty_dataset_returns_zeroes_and_no_misleading_percentages():
    _reset_clean_db()
    with TestClient(app) as client:
        res = client.get("/api/telemetry/creator-dashboard/1")
        assert res.status_code == 200
        body = res.json()

        assert body["total_learners"] == 0
        assert body["total_attempts"] == 0
        assert body["sample_size_status"]["is_empty"] is True
        assert body["sample_size_status"]["small_sample"] is False
        assert body["reassessment_participation"]["numerator"] == 0
        assert body["reassessment_participation"]["denominator"] == 0
        assert body["reassessment_participation"]["rate_percent"] is None
        assert body["demonstrated_understanding_rate"]["numerator"] == 0
        assert body["demonstrated_understanding_rate"]["denominator"] == 0
        assert body["demonstrated_understanding_rate"]["rate_percent"] is None
        assert body["misconception_patterns"] == []
        assert body["progress_over_time"]["available"] is False
        assert body["progress_over_time"]["points"] == []
        assert body["scenario_metrics"][0]["avg_time_seconds"] is None

        # Ensure old prototype fake numbers never appear
        raw = json.dumps(body)
        for fake_val in ("142", "874", "94.2", "58.4", "58.5"):
            assert fake_val not in raw


def test_p4_missing_course_returns_404():
    _reset_clean_db()
    with TestClient(app) as client:
        res = client.get("/api/telemetry/creator-dashboard/9999")
        assert res.status_code == 404


def test_p4_real_aggregation_small_sample_trend_and_privacy(monkeypatch):
    _reset_clean_db()
    secret_key = "AIzaSyDashboardPrivacyTestKey999"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", secret_key)
    _mock_p4_gemini(monkeypatch)

    with TestClient(app) as client:
        db = SessionLocal()
        try:
            learner_b = User(
                email="private_learner_b@secretcorp.org",
                hashed_password="hash",
                role="learner",
                organization_id=1,
            )
            db.add(learner_b)
            db.commit()
            db.refresh(learner_b)
            lid_b = learner_b.user_id
        finally:
            db.close()

        # Learner 1 completes full cycle -> Demonstrated understanding
        d1 = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 1,
                "time_spent_seconds": 10.0,
                "reflection_text": "Private note from alice@secretcorp.org phone 555-222-1111",
            },
        )
        sid1 = d1.json()["tutoring_session_id"]
        client.post(
            "/api/scenarios/1/reflect",
            json={
                "learner_id": 1,
                "previous_branch_id": 1,
                "session_id": sid1,
                "reflection_text": "Skipping mandatory checks risks post-launch exposure.",
            },
        )
        rid1 = client.post(
            "/api/scenarios/1/reassess/start",
            json={"learner_id": 1, "session_id": sid1},
        ).json()["reassessment_id"]
        client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": 1,
                "reassessment_id": rid1,
                "learner_answer": "Refuse security gate bypass and escalate.",
                "learner_reasoning": "Mandatory security validation gates may never be bypassed.",
            },
        )

        # Learner B stops after initial decision -> Developing
        client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": lid_b,
                "branch_id": 1,
                "time_spent_seconds": 20.0,
                "reflection_text": "UniquePrivateMarkerLearnerB",
            },
        )

        # Single-day data -> trend must NOT be shown
        dash1 = client.get("/api/telemetry/creator-dashboard/1").json()
        assert dash1["total_learners"] == 2
        assert dash1["total_attempts"] == 2
        assert dash1["sample_size_status"]["small_sample"] is True
        assert dash1["sample_size_status"]["threshold"] == 5
        assert dash1["reassessment_participation"]["numerator"] == 1
        assert dash1["reassessment_participation"]["denominator"] == 2
        assert dash1["reassessment_participation"]["rate_percent"] == 50.0
        assert dash1["demonstrated_understanding_rate"]["numerator"] == 1
        assert dash1["demonstrated_understanding_rate"]["denominator"] == 2
        assert dash1["demonstrated_understanding_rate"]["rate_percent"] == 50.0
        assert dash1["state_breakdown"]["developing_learners"] == 1
        assert dash1["state_breakdown"]["demonstrated_learners"] == 1
        assert dash1["misconception_patterns"][0]["concept"] == "Deadline-over-security trade-off fallacy"
        assert dash1["misconception_patterns"][0]["occurrences"] == 2
        assert dash1["misconception_patterns"][0]["corrected_count"] == 1
        assert dash1["scenario_metrics"][0]["avg_time_seconds"] == 15.0
        assert dash1["progress_over_time"]["available"] is False

        # Privacy checks: zero PII, raw learner text, expected answers, or API keys
        raw_dash1 = json.dumps(dash1)
        assert "alice@secretcorp.org" not in raw_dash1
        assert "private_learner_b@secretcorp.org" not in raw_dash1
        assert "UniquePrivateMarkerLearnerB" not in raw_dash1
        assert "555-222-1111" not in raw_dash1
        assert secret_key not in raw_dash1
        assert "expected_answer" not in raw_dash1

        # Add a distinct historical date on one real DB record -> trend becomes available cleanly
        db = SessionLocal()
        try:
            first_interaction = db.query(LearnerInteraction).order_by(LearnerInteraction.interaction_id.asc()).first()
            yesterday = datetime.now(timezone.utc) - timedelta(days=1)
            first_interaction.created_at = yesterday
            db.commit()
        finally:
            db.close()

        dash2 = client.get("/api/telemetry/creator-dashboard/1").json()
        assert dash2["progress_over_time"]["available"] is True
        assert dash2["progress_over_time"]["distinct_dates"] == 2
        assert len(dash2["progress_over_time"]["points"]) == 2


def test_p4_passive_telemetry_event_does_not_inflate_accuracy():
    _reset_clean_db()
    with TestClient(app) as client:
        res = client.post(
            "/api/telemetry/event",
            json={
                "learner_id": 1,
                "scenario_id": 1,
                "branch_id": 1,
                "event_type": "pause",
                "time_spent_seconds": 5.0,
                "reflection_text": "paused at bob@acme.com",
            },
        )
        assert res.status_code == 200

    db = SessionLocal()
    try:
        row = db.query(LearnerInteraction).first()
        assert row.accuracy is None
        assert "bob@acme.com" not in (row.reflection_text or "")
    finally:
        db.close()
