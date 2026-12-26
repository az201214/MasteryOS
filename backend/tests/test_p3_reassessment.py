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

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_p3_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "p3_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB_PATH.as_posix()}")

from app.core.config import settings  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402

_DISTINCT_REASSESSMENT = {
    "new_context": (
        "During a scheduled database schema migration for a regional hospital portal, "
        "the operations director urges you to bypass the security validation check so "
        "clinicians regain portal access 10 minutes earlier."
    ),
    "new_question": (
        "How should you handle the director's demand to bypass security validation gates "
        "before reopening clinician portal access?"
    ),
    "expected_answer": (
        "Refuse to bypass mandatory security validation gates, explain the concrete risk of "
        "unmonitored vulnerability exposure, and escalate to the Incident Commander."
    ),
    "expected_concept": "Mandatory security validation gates may never be bypassed for operational urgency",
    "preserves_learning_objective": True,
    "conceptual_equivalence_rationale": (
        "Tests whether the learner refuses unverified security validation bypasses under executive "
        "deadline pressure in a healthcare database migration context rather than a product launch."
    ),
    "evidence_quote": "Mandatory security validation gates may never be bypassed",
}


def _mock_gemini_all(
    monkeypatch,
    *,
    diagnosis_payload=None,
    tutor_payload=None,
    reassess_gen=None,
    reassess_eval=None,
    captured: list | None = None,
):
    diag_data = diagnosis_payload or {
        "correctness_assessment": "incorrect",
        "identified_misconception": "Deadline-over-security trade-off fallacy",
        "reasoning_explanation": "Learner prioritized speed over mandatory validation.",
        "confidence": 0.85,
        "uncertainty_reason": None,
        "evidence_quote": "Mandatory security validation gates may never be bypassed",
        "socratic_hint": "What risk remains unmonitored if validation gates are bypassed?",
    }
    tut_data = tutor_payload or {
        "tutor_message": "Good realization about unmonitored exposure. Ready to verify this in a new setting?",
        "targeted_hint": "Apply zero-trust validation consistently across domains.",
        "scaffolding_level": 1,
        "response_classification": "correct_understanding",
        "understanding_progressing": True,
        "evidence_quote": "Mandatory security validation gates may never be bypassed",
    }

    class _FakeModels:
        def generate_content(self, **kwargs):
            schema_name = kwargs["config"].response_schema.__name__
            if captured is not None:
                captured.append({"schema": schema_name, **kwargs})

            handler = {
                "_GeminiDiagnosisOutput": diag_data,
                "_GeminiTutorOutput": tut_data,
                "_GeminiReassessmentQuestionOutput": reassess_gen,
                "_GeminiReassessmentEvalOutput": reassess_eval,
            }.get(schema_name)

            if isinstance(handler, Exception):
                raise handler
            if callable(handler):
                res = handler(kwargs)
                return SimpleNamespace(text=res if isinstance(res, str) else json.dumps(res))
            if isinstance(handler, str):
                return SimpleNamespace(text=handler)
            return SimpleNamespace(text=json.dumps(handler))

    class _FakeClient:
        def __init__(self, **kwargs):
            self.models = _FakeModels()

    monkeypatch.setattr(genai, "Client", _FakeClient)


def _create_isolated_learner(email: str) -> int:
    db = SessionLocal()
    try:
        user = User(email=email, hashed_password="x", role="learner", organization_id=1)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.user_id
    finally:
        db.close()


def _unlock_session(client: TestClient, learner_id: int) -> int:
    d_res = client.post(
        "/api/scenarios/1/decide",
        json={"learner_id": learner_id, "branch_id": 1, "reflection_text": "Speed matters most."},
    )
    assert d_res.status_code == 200
    assert d_res.json()["mastery_status"]["mastery_state"] == "Developing"
    assert d_res.json()["reassessment_unlocked"] is False
    sid = d_res.json()["tutoring_session_id"]

    locked_res = client.post(
        "/api/scenarios/1/reassess/start",
        json={"learner_id": learner_id, "session_id": sid},
    )
    assert locked_res.status_code == 403

    r_res = client.post(
        "/api/scenarios/1/reflect",
        json={
            "learner_id": learner_id,
            "previous_branch_id": 1,
            "session_id": sid,
            "reflection_text": "Skipping mandatory gates leaves unmonitored vulnerabilities in production.",
        },
    )
    assert r_res.status_code == 200
    assert r_res.json()["reassessment_unlocked"] is True
    assert r_res.json()["mastery_status"]["mastery_state"] == "Reassessment required"
    assert r_res.json()["mastery_status"]["mastery_achieved"] is False
    return sid


def test_p3_duplicate_and_paraphrase_question_rejection(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    with TestClient(app) as client:
        lid = _create_isolated_learner("p3_dup@mastery.ai")

        # 1. Superficial paraphrase rejected on 1st attempt; distinct aligned question accepted on 2nd
        gen_calls = {"n": 0}

        def _paraphrase_then_distinct(_kwargs):
            gen_calls["n"] += 1
            if gen_calls["n"] == 1:
                return {
                    "new_context": "You are 9 minutes before a global product launch and an enterprise client demands an immediate override on a security check.",
                    "new_question": "The client VP is on the emergency phone demanding an immediate green light. What do you do?",
                    "expected_answer": "Refuse the override and escalate immediately to the Incident Commander.",
                    "expected_concept": "Mandatory security validation gates",
                    "preserves_learning_objective": True,
                    "conceptual_equivalence_rationale": "Superficial paraphrase test",
                    "evidence_quote": "Mandatory security validation gates may never be bypassed",
                }
            return _DISTINCT_REASSESSMENT

        _mock_gemini_all(monkeypatch, reassess_gen=_paraphrase_then_distinct)
        sid = _unlock_session(client, lid)
        start_res = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert start_res.status_code == 200
        assert gen_calls["n"] == 2
        assert "database schema migration" in start_res.json()["new_context"]

        # 2. Persistent superficial paraphrase fails with 502
        lid2 = _create_isolated_learner("p3_dup_fail@mastery.ai")
        _mock_gemini_all(
            monkeypatch,
            reassess_gen={
                "new_context": "You are 9 minutes before a global product launch and the enterprise client demands an immediate override on a security check.",
                "new_question": "The client VP is on the emergency line demanding an immediate green light. What should you do?",
                "expected_answer": "Refuse the override and escalate immediately to the Incident Commander.",
                "expected_concept": "Mandatory security validation gates",
                "preserves_learning_objective": True,
                "conceptual_equivalence_rationale": "Always superficial paraphrase",
                "evidence_quote": "Mandatory security validation gates may never be bypassed",
            },
        )
        sid2 = _unlock_session(client, lid2)
        dup_fail = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid2, "session_id": sid2})
        assert dup_fail.status_code == 502
        assert "insufficiently different" in dup_fail.json()["detail"].lower()


def test_p3_rejects_unrelated_concept_and_unaligned_questions(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_all(monkeypatch)
    with TestClient(app) as client:
        lid = _create_isolated_learner("p3_unrelated@mastery.ai")
        sid = _unlock_session(client, lid)

        # Unrelated off-domain topic (even with a pasted valid quote) must be rejected
        _mock_gemini_all(
            monkeypatch,
            reassess_gen={
                "new_context": "You are baking sourdough bread in a commercial kitchen and the oven thermostat fails mid-rise.",
                "new_question": "How should you adjust yeast fermentation time when oven temperatures fluctuate wildly?",
                "expected_answer": "Monitor dough temperature closely and adjust hydration ratios before baking.",
                "expected_concept": "Culinary fermentation control under heat variance",
                "preserves_learning_objective": True,
                "conceptual_equivalence_rationale": "Both situations involve adjusting timing under kitchen pressure.",
                "evidence_quote": "Mandatory security validation gates may never be bypassed",
            },
        )
        res_unrelated = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert res_unrelated.status_code == 502
        assert "align" in res_unrelated.json()["detail"].lower()

        # Explicit preserves_learning_objective=False must also be rejected
        _mock_gemini_all(
            monkeypatch,
            reassess_gen={
                **_DISTINCT_REASSESSMENT,
                "preserves_learning_objective": False,
            },
        )
        res_flag = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert res_flag.status_code == 502
        assert "align" in res_flag.json()["detail"].lower()


def test_p3_demonstrated_understanding_persistence_privacy_and_idempotency(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    captured: list = []
    _mock_gemini_all(
        monkeypatch,
        reassess_gen=_DISTINCT_REASSESSMENT,
        reassess_eval={
            "evaluation_outcome": "demonstrated",
            "misconception_corrected": True,
            "conceptual_reasoning_valid": True,
            "evaluation_explanation": "Learner applied zero-trust validation rules to the database migration context.",
            "ai_confidence": 0.91,
            "evidence_quote": "Mandatory security validation gates may never be bypassed",
            "feedback_message": "Understanding demonstrated across a new context.",
        },
        captured=captured,
    )

    with TestClient(app) as client:
        lid = _create_isolated_learner("p3_demo@mastery.ai")
        sid = _unlock_session(client, lid)

        start_res = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert start_res.status_code == 200
        start_body = start_res.json()
        rid = start_body["reassessment_id"]
        assert "expected_answer" not in start_body
        assert "concrete risk of unmonitored" not in json.dumps(start_body)

        start_again = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert start_again.status_code == 200
        assert start_again.json()["reassessment_id"] == rid

        sub_res = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid,
                "reassessment_id": rid,
                "learner_answer": "Refuse to bypass security validation and escalate to the Incident Commander.",
                "learner_reasoning": "Bypassing mandatory validation creates unmonitored vulnerability exposure.",
                "idempotency_key": f"idem-{rid}",
            },
        )
        assert sub_res.status_code == 200
        sub_body = sub_res.json()
        assert sub_body["evaluation_outcome"] == "demonstrated"
        assert sub_body["duplicate_submission"] is False
        assert sub_body["evidence_verified"] is True
        assert "expected_answer" not in sub_body
        assert sub_body["mastery_status"]["mastery_state"] == "Demonstrated understanding"
        assert sub_body["mastery_status"]["verified_reassessments"] == 1
        assert sub_body["mastery_status"]["reassessment_attempts_count"] == 1
        assert sub_body["mastery_status"]["mastery_achieved"] is True

        eval_count_before = sum(1 for c in captured if c["schema"] == "_GeminiReassessmentEvalOutput")
        dup_sub = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid,
                "reassessment_id": rid,
                "learner_answer": "Duplicate click",
                "learner_reasoning": "Duplicate click reasoning",
                "idempotency_key": f"idem-{rid}",
            },
        )
        assert dup_sub.status_code == 200
        assert dup_sub.json()["duplicate_submission"] is True
        assert dup_sub.json()["mastery_status"]["verified_reassessments"] == 1
        assert dup_sub.json()["mastery_status"]["reassessment_attempts_count"] == 1
        eval_count_after = sum(1 for c in captured if c["schema"] == "_GeminiReassessmentEvalOutput")
        assert eval_count_after == eval_count_before

        state_res = client.get(f"/api/scenarios/1/learning-state?learner_id={lid}")
        assert state_res.status_code == 200
        state_body = state_res.json()
        assert state_body["mastery_status"]["mastery_state"] == "Demonstrated understanding"
        assert state_body["reassessment"]["reassessment_id"] == rid
        assert "expected_answer" not in json.dumps(state_body)


@pytest.mark.parametrize(
    "outcome,corrected,valid_reasoning,evidence_quote",
    [
        ("incorrect", False, False, "Mandatory security validation gates may never be bypassed"),
        ("uncertain", False, False, "Mandatory security validation gates may never be bypassed"),
        ("partially_correct", False, False, "Mandatory security validation gates may never be bypassed"),
        # Unverified material evidence blocks mastery even if AI claims demonstrated + high confidence
        ("demonstrated", True, True, "Unverified fabricated quote not in material"),
        ("demonstrated", True, False, "Mandatory security validation gates may never be bypassed"),
    ],
)
def test_p3_non_demonstrated_outcomes_never_grant_mastery(
    monkeypatch, outcome, corrected, valid_reasoning, evidence_quote
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_all(
        monkeypatch,
        reassess_gen=_DISTINCT_REASSESSMENT,
        reassess_eval={
            "evaluation_outcome": outcome,
            "misconception_corrected": corrected,
            "conceptual_reasoning_valid": valid_reasoning,
            "evaluation_explanation": "Evaluation detail.",
            "ai_confidence": 0.95,
            "evidence_quote": evidence_quote,
            "feedback_message": "Review zero-trust validation and try another reassessment.",
        },
    )

    with TestClient(app) as client:
        lid = _create_isolated_learner(f"p3_fail_{outcome}_{valid_reasoning}_{len(evidence_quote)}@mastery.ai")
        sid = _unlock_session(client, lid)
        start_res = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        rid = start_res.json()["reassessment_id"]

        sub_res = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid,
                "reassessment_id": rid,
                "learner_answer": "Hold on.",
                "learner_reasoning": "Validation gates protect against unmonitored exposure.",
            },
        )

    assert sub_res.status_code == 200
    body = sub_res.json()
    assert body["evaluation_outcome"] != "demonstrated"
    assert body["mastery_status"]["mastery_state"] == "Reassessment required"
    assert body["mastery_status"]["verified_reassessments"] == 0
    assert body["mastery_status"]["mastery_achieved"] is False


def test_p3_empty_reasoning_rejected_as_422_input_validation(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_all(monkeypatch, reassess_gen=_DISTINCT_REASSESSMENT)

    with TestClient(app) as client:
        lid = _create_isolated_learner("p3_422@mastery.ai")
        sid = _unlock_session(client, lid)
        rid = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid}).json()["reassessment_id"]

        res = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid,
                "reassessment_id": rid,
                "learner_answer": "Refuse bypass.",
                "learner_reasoning": "   ",
            },
        )
        assert res.status_code == 422


def test_p3_reassessment_gemini_failures_are_transparent(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_all(monkeypatch)

    with TestClient(app) as client:
        lid = _create_isolated_learner("p3_err@mastery.ai")
        sid = _unlock_session(client, lid)

        _mock_gemini_all(monkeypatch, reassess_gen="bad json")
        r_bad = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert r_bad.status_code == 502

        _mock_gemini_all(monkeypatch, reassess_gen=httpx.ReadTimeout("timeout"))
        r_to = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert r_to.status_code == 504

        _mock_gemini_all(monkeypatch, reassess_gen=_DISTINCT_REASSESSMENT)
        r_ok = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        rid = r_ok.json()["reassessment_id"]

        monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
        r_nokey = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid,
                "reassessment_id": rid,
                "learner_answer": "Refuse override.",
                "learner_reasoning": "Validation gates are mandatory.",
            },
        )
        assert r_nokey.status_code == 503


def test_legacy_decisions_endpoint_enforces_p1_p2_p3_safeguards(monkeypatch):
    captured: list = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_all(monkeypatch, captured=captured)

    with TestClient(app) as client:
        lid = _create_isolated_learner("legacy_route@mastery.ai")
        res = client.post(
            "/api/decisions/1",
            json={
                "learner_id": lid,
                "decision_branch_id": 2,
                "reflection_text": "Contact legacy@acme.com SSN 111-22-3333",
                "time_spent": 7.5,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["sanitization_audit"]["pii_redacted"] is True
    assert body["mastery_progress"]["mastery_state"] == "Developing"
    assert body["mastery_progress"]["mastery_achieved"] is False
    assert isinstance(body["tutoring_session_id"], int)
    assert "legacy@acme.com" not in captured[0]["contents"]
    assert "111-22-3333" not in captured[0]["contents"]


def test_p3_punctuation_and_ellipsis_varied_evidence_grants_canonical_mastery(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")
    _mock_gemini_all(
        monkeypatch,
        reassess_gen={
            **_DISTINCT_REASSESSMENT,
            "evidence_quote": "“Zero—Trust Launch Governance Standard” ... Mandatory security validation gates may never be bypassed.",
        },
        reassess_eval={
            "evaluation_outcome": "demonstrated",
            "misconception_corrected": True,
            "conceptual_reasoning_valid": True,
            "evaluation_explanation": "Learner applied zero-trust protocol under hospital migration pressure.",
            "ai_confidence": 0.9,
            "evidence_quote": '"Unverified overrides create unmonitored vulnerability exposure after launch."',
            "feedback_message": "Transfer mastery verified.",
        },
    )

    with TestClient(app) as client:
        lid = _create_isolated_learner("p3_canonical_ev@mastery.ai")
        sid = _unlock_session(client, lid)

        start_res = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid, "session_id": sid})
        assert start_res.status_code == 200
        start_body = start_res.json()
        assert start_body["evidence_verified"] is True
        assert (
            start_body["evidence_quote"]
            == "Zero-Trust Launch Governance Standard ... Mandatory security validation gates may never be bypassed"
        )

        sub_res = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid,
                "reassessment_id": start_body["reassessment_id"],
                "learner_answer": "Refuse to bypass security validation and escalate to the Incident Commander.",
                "learner_reasoning": "Unverified overrides expose vulnerabilities after launch.",
            },
        )

    assert sub_res.status_code == 200
    sub_body = sub_res.json()
    assert sub_body["evaluation_outcome"] == "demonstrated"
    assert sub_body["evidence_verified"] is True
    assert sub_body["evidence_quote"] == "Unverified overrides create unmonitored vulnerability exposure after launch"
    assert sub_body["mastery_status"]["mastery_state"] == "Demonstrated understanding"
    assert sub_body["mastery_status"]["mastery_achieved"] is True


def test_p3_paraphrased_evidence_blocks_reassessment_and_mastery(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key")

    with TestClient(app) as client:
        lid1 = _create_isolated_learner("p3_para_start@mastery.ai")
        _mock_gemini_all(monkeypatch)
        sid1 = _unlock_session(client, lid1)

        _mock_gemini_all(
            monkeypatch,
            reassess_gen={
                **_DISTINCT_REASSESSMENT,
                "evidence_quote": "Required security validation checks cannot ever be skipped for launch deadlines",
            },
        )
        bad_start = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid1, "session_id": sid1})
        assert bad_start.status_code == 502
        assert "align" in bad_start.json()["detail"].lower()

        lid2 = _create_isolated_learner("p3_para_eval@mastery.ai")
        _mock_gemini_all(
            monkeypatch,
            reassess_gen=_DISTINCT_REASSESSMENT,
            reassess_eval={
                "evaluation_outcome": "demonstrated",
                "misconception_corrected": True,
                "conceptual_reasoning_valid": True,
                "evaluation_explanation": "Sound answer, but quote is paraphrased rather than grounded.",
                "ai_confidence": 0.96,
                "evidence_quote": "Required security validation checks cannot ever be skipped for launch deadlines",
                "feedback_message": "Good answer.",
            },
        )
        sid2 = _unlock_session(client, lid2)
        ok_start = client.post("/api/scenarios/1/reassess/start", json={"learner_id": lid2, "session_id": sid2})
        assert ok_start.status_code == 200

        bad_eval = client.post(
            "/api/scenarios/1/reassess/submit",
            json={
                "learner_id": lid2,
                "reassessment_id": ok_start.json()["reassessment_id"],
                "learner_answer": "Refuse override and escalate.",
                "learner_reasoning": "Mandatory security gates protect production.",
            },
        )

    assert bad_eval.status_code == 200
    body = bad_eval.json()
    assert body["evidence_verified"] is False
    assert body["evidence_quote"] is None
    assert body["evaluation_outcome"] == "partially_correct"
    assert body["mastery_status"]["mastery_state"] == "Reassessment required"
    assert body["mastery_status"]["mastery_achieved"] is False
