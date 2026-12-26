import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

import httpx
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_openai_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "openai_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB_PATH.as_posix()}")

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.services.gemini_service import (  # noqa: E402
    GeminiConfigError,
    GeminiMalformedResponseError,
    _GeminiDiagnosisOutput,
    _GeminiReassessmentEvalOutput,
    _GeminiReassessmentQuestionOutput,
    _GeminiTutorOutput,
    gemini_diagnosis_service,
    to_openai_strict_schema,
)


def _walk_schema_nodes(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk_schema_nodes(v)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_schema_nodes(item)


def _openai_http_response(status_code: int, body: dict | str, headers: dict | None = None):
    if isinstance(body, str):
        return httpx.Response(status_code=status_code, text=body, headers=headers)
    return httpx.Response(status_code=status_code, json=body, headers=headers)


def test_openai_strict_schema_normalizes_all_four_models():
    for model_cls in (
        _GeminiDiagnosisOutput,
        _GeminiTutorOutput,
        _GeminiReassessmentQuestionOutput,
        _GeminiReassessmentEvalOutput,
    ):
        strict = to_openai_strict_schema(model_cls)
        assert strict["type"] == "object"
        assert strict["additionalProperties"] is False
        assert set(strict["required"]) == set(strict["properties"].keys())

        # Optional nullable fields remain nullable AND required
        ev_schema = strict["properties"]["evidence_quote"]
        assert "anyOf" in ev_schema
        assert {"type": "null"} in ev_schema["anyOf"]
        assert {"type": "string"} in ev_schema["anyOf"]
        assert "evidence_quote" in strict["required"]

        # Unsupported keywords removed, supported metadata preserved
        for node in _walk_schema_nodes(strict):
            for forbidden in ("minLength", "maxLength", "minimum", "maximum", "default"):
                assert forbidden not in node
            if node.get("type") == "object" or "properties" in node:
                assert node.get("additionalProperties") is False
                assert set(node.get("required", [])) == set(node.get("properties", {}).keys())

        if model_cls is _GeminiDiagnosisOutput:
            assert strict["properties"]["correctness_assessment"]["enum"] == [
                "correct",
                "incorrect",
                "uncertain",
            ]
            assert "title" in strict["properties"]["socratic_hint"]


def test_openai_strict_schema_handles_defs_ref_arrays_and_nested_objects():
    class _NestedItem(BaseModel):
        model_config = ConfigDict(extra="forbid")
        label: str = Field(..., min_length=2, max_length=50)
        note: Optional[str] = Field(default=None, max_length=100)

    class _ParentModel(BaseModel):
        model_config = ConfigDict(extra="forbid")
        primary: _NestedItem
        optional_ref: Optional[_NestedItem] = None
        items_list: List[_NestedItem]

    strict = to_openai_strict_schema(_ParentModel)
    assert "$defs" in strict
    nested_def = strict["$defs"]["_NestedItem"]
    assert nested_def["additionalProperties"] is False
    assert set(nested_def["required"]) == {"label", "note"}
    assert "minLength" not in nested_def["properties"]["label"]
    assert "default" not in nested_def["properties"]["note"]
    assert strict["properties"]["primary"] == {"$ref": "#/$defs/_NestedItem"}
    assert "default" not in strict["properties"]["optional_ref"]
    assert strict["properties"]["items_list"]["items"] == {"$ref": "#/$defs/_NestedItem"}
    assert set(strict["required"]) == {"primary", "optional_ref", "items_list"}


def test_openai_all_four_service_methods_and_nullable_evidence(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-valid-mock-key")
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-4.1-mini")

    captured_requests: list = []

    def _fake_post(url, *, headers=None, json=None, timeout=None):
        captured_requests.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        schema_name = json["response_format"]["json_schema"]["name"]
        payloads = {
            "_GeminiDiagnosisOutput": {
                "correctness_assessment": "correct",
                "identified_misconception": "Insufficient reasoning evidence",
                "reasoning_explanation": "Choice is optimal, reasoning is brief.",
                "confidence": 0.48,  # triggers <0.6 uncertain normalization
                "uncertainty_reason": None,
                "evidence_quote": None,
                "socratic_hint": "Why must mandatory security checks never be bypassed for press timing?",
            },
            "_GeminiTutorOutput": {
                "tutor_message": "Good insight—unmonitored exposure stays live after launch. Who do you escalate to?",
                "targeted_hint": "Check the escalation role in the Zero-Trust Launch Governance Standard.",
                "scaffolding_level": 2,
                "response_classification": "correct_understanding",
                "understanding_progressing": True,
                "evidence_quote": "escalate immediately to the Incident Commander",
            },
            "_GeminiReassessmentQuestionOutput": {
                "new_context": (
                    "During a hospital portal database migration, a clinic director pressures you "
                    "to skip mandatory security validation gates before morning rounds."
                ),
                "new_question": "What action should you take when asked to bypass security validation gates during this migration?",
                "expected_answer": (
                    "Refuse to bypass mandatory security validation gates, explain the concrete "
                    "vulnerability exposure risk, and escalate to the Incident Commander."
                ),
                "expected_concept": "Mandatory security validation gates may never be bypassed under deadline pressure",
                "preserves_learning_objective": True,
                "conceptual_equivalence_rationale": "Transfers refusal of unverified security bypasses from launch to hospital migration.",
                "evidence_quote": "Mandatory security validation gates may never be bypassed",
            },
            "_GeminiReassessmentEvalOutput": {
                "evaluation_outcome": "demonstrated",
                "misconception_corrected": True,
                "conceptual_reasoning_valid": True,
                "evaluation_explanation": "Learner applied zero-trust validation refusal and escalation.",
                "ai_confidence": 0.94,
                "evidence_quote": "Fabricated quote not present in material",  # stripped server-side
                "feedback_message": "Strong transfer reasoning.",
            },
        }
        import json as _json

        return _openai_http_response(
            200,
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": _json.dumps(payloads[schema_name]), "refusal": None},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", _fake_post)

    material = (
        "Zero-Trust Launch Governance Standard: Mandatory security validation gates may never be "
        "bypassed for press or commercial deadlines. Escalate immediately to the Incident Commander."
    )

    diag = gemini_diagnosis_service.diagnose_misconception(
        learning_material=material,
        question="Approve override?",
        expected_answer="Refuse override and escalate to the Incident Commander.",
        learner_choice="Refuse override",
        learner_reasoning="Seems safer",
        is_optimal_choice=True,
    )
    assert diag.correctness_assessment == "uncertain"
    assert diag.uncertainty_reason is not None
    assert diag.evidence_quote is None
    assert diag.evidence_verified is False

    tutor = gemini_diagnosis_service.generate_socratic_turn(
        learning_material=material,
        question="Approve override?",
        expected_answer="Refuse override and escalate to the Incident Commander.",
        learner_initial_answer="Refuse override",
        diagnosed_correctness="uncertain",
        diagnosed_misconception="Insufficient reasoning evidence",
        diagnosis_explanation="Brief reasoning",
        previous_turns=[],
        latest_learner_message="Because unverified code exposes vulnerabilities.",
    )
    assert tutor.evidence_verified is True
    assert tutor.evidence_quote == "Escalate immediately to the Incident Commander"

    gen = gemini_diagnosis_service.generate_reassessment_question(
        learning_material=material,
        original_context="10 minutes before global product launch.",
        original_question="The client VP demands green light. What do you do?",
        expected_answer="Refuse override and escalate to the Incident Commander.",
        target_concept="Mandatory security validation gates",
    )
    assert gen.evidence_verified is True
    assert "hospital portal" in gen.new_context

    eval_res = gemini_diagnosis_service.evaluate_reassessment(
        learning_material=material,
        new_context=gen.new_context,
        new_question=gen.new_question,
        expected_answer=gen.expected_answer,
        expected_concept=gen.expected_concept,
        original_misconception="Deadline-over-security",
        learner_answer="Refuse and escalate",
        learner_reasoning="Mandatory gates protect against exposure.",
    )
    assert eval_res.evaluation_outcome == "demonstrated"
    assert eval_res.evidence_verified is False
    assert eval_res.evidence_quote is None

    assert len(captured_requests) == 4
    for req in captured_requests:
        assert req["url"] == "https://api.openai.com/v1/chat/completions"
        assert req["headers"]["Authorization"] == "Bearer sk-test-valid-mock-key"
        assert req["json"]["response_format"]["json_schema"]["strict"] is True


def test_openai_missing_key_and_unsupported_provider_fail_closed(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("httpx.post must not be called when OPENAI_API_KEY is missing")

    monkeypatch.setattr(httpx, "post", _fail_if_called)

    with TestClient(app) as client:
        res = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Override is faster."},
        )
    assert res.status_code == 503
    assert "OPENAI_API_KEY is not configured" in res.json()["detail"]

    monkeypatch.setattr(settings, "LLM_PROVIDER", "unknown-provider")
    try:
        gemini_diagnosis_service._invoke_structured(
            system_instruction="sys",
            prompt="user",
            response_schema=_GeminiDiagnosisOutput,
        )
        raise AssertionError("Expected GeminiConfigError")
    except GeminiConfigError as exc:
        assert exc.status_code == 503


def test_openai_timeout_refusal_invalid_schema_and_secret_redaction(monkeypatch, caplog):
    secret = "sk-proj-TestSecretNeverLogOrExpose12345"
    pii_prompt_text = "Contact alice.dev@example.com or 555-222-3333"
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", secret)

    with TestClient(app) as client:
        # 1. Timeout -> 504
        monkeypatch.setattr(httpx, "post", lambda *a, **kw: (_ for _ in ()).throw(httpx.ReadTimeout("timeout")))
        res_timeout = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": pii_prompt_text},
        )
        assert res_timeout.status_code == 504

        # 2. Upstream 401/500 with echoed secret in body -> 502 with zero secret or prompt leak
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            monkeypatch.setattr(
                httpx,
                "post",
                lambda *a, **kw: _openai_http_response(
                    401,
                    {"error": {"message": f"Invalid key {secret}; prompt was {pii_prompt_text}"}},
                ),
            )
            res_err = client.post(
                "/api/scenarios/1/decide",
                json={"learner_id": 1, "branch_id": 1, "reflection_text": pii_prompt_text},
            )
        assert res_err.status_code == 502
        assert secret not in res_err.text
        assert "Bearer" not in res_err.text
        assert "alice.dev@example.com" not in res_err.text
        assert secret not in caplog.text
        assert "Bearer" not in caplog.text
        assert "alice.dev@example.com" not in caplog.text

        # 3. Refusal -> 502
        monkeypatch.setattr(
            httpx,
            "post",
            lambda *a, **kw: _openai_http_response(
                200,
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": None, "refusal": "Policy refusal"},
                        }
                    ]
                },
            ),
        )
        res_refusal = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )
        assert res_refusal.status_code == 502
        assert "refused" in res_refusal.json()["detail"].lower()

        # 4. Invalid Pydantic constraint (confidence=1.9) -> 502
        monkeypatch.setattr(
            httpx,
            "post",
            lambda *a, **kw: _openai_http_response(
                200,
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": json.dumps(
                                    {
                                        "correctness_assessment": "incorrect",
                                        "identified_misconception": "Test",
                                        "reasoning_explanation": "Test",
                                        "confidence": 1.9,
                                        "uncertainty_reason": None,
                                        "evidence_quote": None,
                                        "socratic_hint": "Why?",
                                    }
                                )
                            },
                        }
                    ]
                },
            ),
        )
        res_bad = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )
        assert res_bad.status_code == 502

        # 5. Malformed JSON -> 502
        monkeypatch.setattr(
            httpx,
            "post",
            lambda *a, **kw: _openai_http_response(
                200,
                {"choices": [{"finish_reason": "stop", "message": {"content": "{not-json"}}]},
            ),
        )
        res_malformed = client.post(
            "/api/scenarios/1/decide",
            json={"learner_id": 1, "branch_id": 1, "reflection_text": "Test"},
        )
        assert res_malformed.status_code == 502


def test_openai_end_to_end_pii_sanitization_and_pipeline_integration(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-pipeline-key")
    captured_prompts: list[str] = []

    def _fake_post(url, *, headers=None, json=None, timeout=None):
        captured_prompts.append(json["messages"][1]["content"])
        return _openai_http_response(
            200,
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": __import__("json").dumps(
                                {
                                    "correctness_assessment": "incorrect",
                                    "identified_misconception": "Deadline-over-security fallacy",
                                    "reasoning_explanation": "Prioritized commercial deadline over validation.",
                                    "confidence": 0.9,
                                    "uncertainty_reason": None,
                                    "evidence_quote": "Mandatory security validation gates may never be bypassed",
                                    "socratic_hint": "What vulnerability exposure remains if you skip validation?",
                                }
                            )
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", _fake_post)

    with TestClient(app) as client:
        db = SessionLocal()
        try:
            user = User(email="openai_e2e@mastery.ai", hashed_password="x", role="learner", organization_id=1)
            db.add(user)
            db.commit()
            db.refresh(user)
            lid = user.user_id
        finally:
            db.close()

        res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": lid,
                "branch_id": 1,
                "reflection_text": "VP bob@acme.com told me on 555-321-9876 to ship now.",
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["sanitization_audit"]["pii_redacted"] is True
    assert body["diagnosis"]["evidence_verified"] is True
    assert body["mastery_status"]["mastery_state"] == "Developing"
    assert "bob@acme.com" not in captured_prompts[0]
    assert "[EMAIL_REDACTED]" in captured_prompts[0]
    assert "[PHONE_REDACTED]" in captured_prompts[0]


def test_health_and_admin_overview_report_active_provider_without_secrets(monkeypatch):
    gemini_secret = "AIzaSyFakeGeminiKey999"
    openai_secret = "sk-proj-FakeOpenAIKey999"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", gemini_secret)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", openai_secret)

    with TestClient(app) as client:
        monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
        h_gem = client.get("/health")
        a_gem = client.get("/api/admin/system-overview")
        assert h_gem.status_code == 200
        assert a_gem.status_code == 200
        assert h_gem.json()["llm_provider"] == "gemini"
        assert h_gem.json()["llm_model"] == settings.GEMINI_MODEL
        assert h_gem.json()["llm_configured"] is True
        assert a_gem.json()["llm_provider"] == "gemini"

        monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
        h_oai = client.get("/health")
        a_oai = client.get("/api/admin/system-overview")
        assert h_oai.status_code == 200
        assert a_oai.status_code == 200
        assert h_oai.json()["llm_provider"] == "openai"
        assert h_oai.json()["llm_model"] == settings.OPENAI_MODEL
        assert h_oai.json()["llm_configured"] is True
        assert a_oai.json()["llm_provider"] == "openai"
        assert a_oai.json()["llm_model"] == settings.OPENAI_MODEL
        assert gemini_secret not in h_oai.text and openai_secret not in h_oai.text
        assert gemini_secret not in a_oai.text and openai_secret not in a_oai.text
