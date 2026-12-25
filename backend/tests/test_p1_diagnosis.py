import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient
from google import genai
from google.genai import errors as genai_errors

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_p1_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "p1_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB_PATH.as_posix()}")

from app.core.config import settings  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.decision_branch import DecisionBranch  # noqa: E402
from app.models.scenario import Scenario  # noqa: E402


def _mock_gemini(monkeypatch, payload_or_exc, capture: dict | None = None):
    """Helper to mock genai.Client for deterministic P1 tests."""

    class _FakeModels:
        def generate_content(self, **kwargs):
            if capture is not None:
                capture.update(kwargs)
            if isinstance(payload_or_exc, Exception):
                raise payload_or_exc
            if isinstance(payload_or_exc, str):
                return SimpleNamespace(text=payload_or_exc)
            return SimpleNamespace(text=json.dumps(payload_or_exc))

    class _FakeClient:
        def __init__(self, **kwargs):
            if capture is not None:
                capture["client_kwargs"] = kwargs
            self.models = _FakeModels()

    monkeypatch.setattr(genai, "Client", _FakeClient)


def test_p1_diagnosis_success_grounded_and_evidence_verified(monkeypatch):
    capture: dict = {}
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini(
        monkeypatch,
        {
            "correctness_assessment": "incorrect",
            "identified_misconception": "Deadline-over-security trade-off fallacy",
            "reasoning_explanation": "Learner prioritized avoiding press embarrassment over mandatory security gates.",
            "confidence": 0.88,
            "uncertainty_reason": None,
            "evidence_quote": "Unverified overrides create unmonitored vulnerability exposure after launch",
            "socratic_hint": "If an unverified release exposes customer data two hours later, how does that affect press trust?",
        },
        capture=capture,
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 1,
                "time_spent_seconds": 9.0,
                "reflection_text": "The client VP needs the press launch on time.",
            },
        )

    assert res.status_code == 200
    body = res.json()
    diag = body["diagnosis"]
    assert diag["correctness_assessment"] == "incorrect"
    assert diag["identified_misconception"] == "Deadline-over-security trade-off fallacy"
    assert diag["confidence"] == 0.88
    assert diag["evidence_verified"] is True
    assert "Unverified overrides" in diag["evidence_quote"]
    assert body["socratic_prompt"] == diag["socratic_hint"]

    # Grounding verified in prompt sent to Gemini
    prompt = capture["contents"]
    assert "Zero-Trust Launch Governance Standard" in prompt
    assert "EXPECTED ANSWER & RATIONALE" in prompt
    assert "The client VP needs the press launch on time." in prompt
    assert capture["client_kwargs"]["api_key"] == "test-secret-api-key"


def test_p1_ungrounded_evidence_quote_is_stripped(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini(
        monkeypatch,
        {
            "correctness_assessment": "incorrect",
            "identified_misconception": "Shortcuts undermine visibility",
            "reasoning_explanation": "Learner assumed a partial check is sufficient.",
            "confidence": 0.82,
            "uncertainty_reason": None,
            "evidence_quote": "Hallucinated policy sentence that does not exist in material.",
            "socratic_hint": "What happens across regions when only partial checks run?",
        },
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 3,
                "reflection_text": "Partial checks seemed faster.",
            },
        )

    assert res.status_code == 200
    diag = res.json()["diagnosis"]
    assert diag["evidence_verified"] is False
    assert diag["evidence_quote"] is None


def test_p1_distinguishes_uncertainty_from_incorrect(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    # Low confidence (< 0.6) must normalize to "uncertain", never "incorrect" or "correct"
    _mock_gemini(
        monkeypatch,
        {
            "correctness_assessment": "correct",
            "identified_misconception": "Insufficient reasoning evidence",
            "reasoning_explanation": "Learner selected the right option without explaining why.",
            "confidence": 0.45,
            "uncertainty_reason": None,
            "evidence_quote": None,
            "socratic_hint": "Can you explain why escalating to the Incident Commander beats an override here?",
        },
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 2,
                "reflection_text": "",
            },
        )

    assert res.status_code == 200
    diag = res.json()["diagnosis"]
    assert diag["correctness_assessment"] == "uncertain"
    assert diag["confidence"] == 0.45
    assert diag["uncertainty_reason"]


def test_p1_missing_api_key_returns_503_without_fake_fallback(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    def _fail_if_called(**kwargs):
        raise AssertionError("genai.Client should not be called when API key is missing")

    monkeypatch.setattr(genai, "Client", _fail_if_called)

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Override is faster."},
        )

    assert res.status_code == 503
    assert "GEMINI_API_KEY is not configured" in res.json()["detail"]
    assert "socratic_prompt" not in res.json()


def test_p1_malformed_response_returns_502(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini(monkeypatch, "not valid json at all")

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )

    assert res.status_code == 502
    assert "malformed" in res.json()["detail"].lower()


def test_p1_out_of_range_confidence_rejected_as_502(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini(
        monkeypatch,
        {
            "correctness_assessment": "incorrect",
            "identified_misconception": "Test",
            "reasoning_explanation": "Test",
            "confidence": 1.75,
            "socratic_hint": "Why?",
        },
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )

    assert res.status_code == 502


def test_p1_timeout_returns_504_transparently(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini(monkeypatch, httpx.ReadTimeout("timed out"))

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )

    assert res.status_code == 504
    assert "timed out" in res.json()["detail"].lower()


def test_p1_api_error_returns_502_and_redacts_secrets(monkeypatch):
    secret_marker = "AIzaSyFakeSecretNeverLeak12345"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", secret_marker)
    api_err = genai_errors.APIError(
        500,
        {"error": {"message": f"upstream failure with {secret_marker}"}},
        None,
    )
    _mock_gemini(monkeypatch, api_err)

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )

    assert res.status_code == 502
    assert secret_marker not in res.text
    assert "AIza" not in res.text


def test_armored_decision_sanitizes_pii_and_uses_actual_scenario_difficulty(monkeypatch):
    """Regression test: decisions_with_armor.py must use scenario.difficulty instead of hardcoded 2."""
    capture: dict = {}
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini(
        monkeypatch,
        {
            "correctness_assessment": "correct",
            "identified_misconception": "No misconception detected",
            "reasoning_explanation": "Learner cited zero-trust protocol.",
            "confidence": 0.92,
            "uncertainty_reason": None,
            "evidence_quote": "Mandatory security validation gates may never be bypassed",
            "socratic_hint": "How would you document this escalation in the incident log?",
        },
        capture=capture,
    )

    with TestClient(app) as client:
        db = SessionLocal()
        try:
            high_diff_scenario = Scenario(
                course_id=1,
                context="High difficulty security incident.",
                decision_point="Approve unverified hotfix?",
                scenario_type="critical_incident",
                difficulty=4,
                learning_material="Mandatory security validation gates may never be bypassed.",
                expected_answer="Escalate and verify before release.",
            )
            db.add(high_diff_scenario)
            db.commit()
            db.refresh(high_diff_scenario)

            opt_branch = DecisionBranch(
                scenario_id=high_diff_scenario.scenario_id,
                choice_text="Refuse and escalate.",
                consequence="Safe rollout.",
                is_optimal=True,
                socratic_prompt="",
            )
            db.add(opt_branch)
            db.commit()
            db.refresh(opt_branch)
            s_id = high_diff_scenario.scenario_id
            b_id = opt_branch.branch_id
        finally:
            db.close()

        res = client.post(
            f"/api/decisions-armored/{s_id}/decide-safe",
            json={
                "learner_id": 1,
                "branch_id": b_id,
                "time_spent_seconds": 12.0,
                "reflection_text": "My boss john.doe@acme.com called 555-123-4567 about zero-trust.",
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["sanitization_audit"]["pii_redacted"] is True
    assert "john.doe@acme.com" not in capture["contents"]
    assert "555-123-4567" not in capture["contents"]
    assert "[EMAIL_REDACTED]" in capture["contents"]
    # With difficulty=4 and 100% success rate, next_difficulty must adapt from 4 -> 5 (not 2 -> 3)
    assert body["next_adaptation"]["next_difficulty"] == 5
