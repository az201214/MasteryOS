# MasteryOS Architecture Explanation

## 1. System Overview

MasteryOS is a local-first, full-stack web application built with a **React 18 + Vite** frontend, a **FastAPI + SQLAlchemy + Alembic** backend, **SQLite** persistence, and structured-output AI integration (**Google Gemini** via `google-genai` by default, with an **optional OpenAI** provider via `httpx`).

```mermaid
flowchart LR
    UI["React 18 + Vite Frontend<br/>OnboardingGuide / ScenarioPlayer / TelemetryDashboard / AdminPage"]
    API["FastAPI Backend<br/>/health, /api/scenarios/*, /api/telemetry/*, /api/admin/*"]
    Armor["ModelArmorSanitizer<br/>PII Redaction"]
    Pipeline["decision_pipeline.py<br/>Diagnosis, Tutoring, Reassessment, Mastery Rules"]
    Provider["GeminiDiagnosisService<br/>LLM_PROVIDER=gemini (default) or openai (optional)<br/>Strict Schema Normalizer + Alignment Checks"]
    DB[("SQLite (mastery.db)<br/>11 SQLAlchemy Tables (Alembic 001-004)")]

    UI -->|REST JSON via /api proxy| API
    API --> Pipeline
    Pipeline --> Armor
    Armor --> Provider
    Pipeline --> DB
    API --> Aggregator["TelemetryAggregator"] --> DB
```

---

## 2. Frontend Layer (`frontend/src/`)

- **`App.jsx`, `OnboardingGuide.jsx`, & `onboardingState.js`:**
  - Client-side router (`react-router-dom`) exposing `/`, `/creator`, and `/admin`, plus a persistent **Help / Guide** button in the header.
  - First-visit 4-step **Onboarding Guide** modal explaining MasteryOS, live API key requirements, the 6-part learner workflow, and all Creator Dashboard metrics/denominators, with `Back`/`Next`, progress indicators, `Skip Guide`, `Finish`, and non-blocking `localStorage` persistence (`masteryos.onboarding.v1`, no sensitive data).
- **`LearnerPage.jsx`, `ScenarioPlayer.jsx`, & `ProgressTracker.jsx`:**
  - Loads Scenario #1 (`GET /api/scenarios/1`) and persisted state (`GET /api/scenarios/1/learning-state?learner_id=1`) for page-refresh restoration.
  - Displays context, decision point, and `learning_material` (never `expected_answer`).
  - Captures branch choice, initial reasoning, and elapsed decision time; renders structured diagnosis (`correct`, `uncertain`, `incorrect`), verified material quotes, multi-turn tutoring thread, and idempotent reassessment (`idempotency_key: reassess-<id>`).
- **`CreatorPage.jsx` & `TelemetryDashboard.jsx`:**
  - Fetches `GET /api/telemetry/creator-dashboard/{courseId}` and renders KPI cards with `n = numerator/denominator` sample sizes, empty/small-sample alerts, a Recharts state-distribution bar chart, a conditional multi-day line chart, and misconception/scenario tables. (`ScenarioBuilder.jsx` is explicitly marked as a disabled prototype preview.)
- **`AdminPage.jsx`:** Queries `GET /api/admin/system-overview` to display active `llm_provider`, `llm_model`, `llm_configured` boolean status, PII sanitizer status, and live SQLite table counts.

---

## 3. Backend Layer (`backend/app/`)

### Key Endpoints
- `GET /health` & `GET /api/admin/system-overview`: Runtime health, DB backend (`sqlite`), active `llm_provider` (`gemini` default or `openai`), `llm_model`, boolean `llm_configured`, plus backward-compatible `gemini_model` / `gemini_configured` fields (never exposes secret values).
- `GET /api/scenarios/{id}` & `GET /api/scenarios/{id}/learning-state`: Returns scenario details (excluding `expected_answer`) and restores the learner's latest `TutoringSession`, `TutoringTurn` list, `ReassessmentAttempt`, and `MasteryProgress`.
- `POST /api/scenarios/{id}/decide` (and `/api/decisions-armored/{id}/decide-safe`, `/api/decisions/{id}`): Shared entry into `process_scenario_decision()`.
- `POST /api/scenarios/{id}/reflect` & `GET /api/scenarios/{id}/tutor-session/{session_id}`: Multi-turn Socratic tutoring turns.
- `POST /api/scenarios/{id}/reassess/start` & `POST /api/scenarios/{id}/reassess/submit`: Transfer question generation and evidence-gated evaluation.
- `GET /api/telemetry/creator-dashboard/{course_id}` & `POST /api/telemetry/event`: Aggregated SQLite analytics and sanitized passive telemetry logging (`accuracy=None`).

---

## 4. AI Provider Integration & Guardrails (`backend/app/services/gemini_service.py` & `config.py`)

- **Provider Configuration (`config.py`):**
  - `LLM_PROVIDER` defaults to `"gemini"` (`GEMINI_API_KEY`, `GEMINI_MODEL="gemini-2.5-flash"`, `GEMINI_TIMEOUT_SECONDS=15.0`).
  - Optional `"openai"` mode (`OPENAI_API_KEY`, `OPENAI_MODEL="gpt-4.1-mini"`, `OPENAI_TIMEOUT_SECONDS=25.0`) posts exclusively to the fixed endpoint `https://api.openai.com/v1/chat/completions` via `httpx` (no configurable base URL).
- **Strict Schema Handling:**
  - Gemini uses `google-genai` `response_schema`.
  - OpenAI uses `to_openai_strict_schema()`, which recursively preserves supported metadata (`$defs`, `$ref`, `title`, `description`, `enum`, `anyOf`, arrays), strips strict-unsupported validation keywords (`minLength`, `maxLength`, `minimum`, `maximum`, `default`, and `$ref` siblings), enforces `additionalProperties: false`, and requires all object properties while keeping nullable `Optional` fields nullable. All Pydantic validation rules remain enforced server-side via `model_validate_json()`.
- **Transparent Failure Handling & Secret Safety:**
  - Missing/placeholder key or unsupported `LLM_PROVIDER` → HTTP `503` (`GeminiConfigError`)
  - Request timeout / upstream `408`/`504` → HTTP `504` (`GeminiTimeoutError`)
  - Upstream HTTP errors, OpenAI `message.refusal`, incomplete `finish_reason`, malformed JSON, or Pydantic validation errors → HTTP `502`
  - Logs record only exception types or HTTP status codes—never API keys, `Authorization` headers, prompts, learner responses, or upstream response bodies.
- **Evidence Grounding & Alignment:**
  - `verify_evidence_quote()` verifies `evidence_quote` against `learning_material` using deterministic linear-time outer/ellipsis cleaning (`_clean_outer_evidence_quote()`, `_split_on_ellipses()`) and ordered contiguous token-span matching (`_tokenize_with_spans()` preserving stopwords, negations, signed numbers, decimals, and version identifiers, with exact un-lowercased Unicode offsets). It supports bounded same-sentence ellipses (`<= 2` internal ellipses, `>= 3` contiguous tokens/segment, `>= 8` alphanumeric characters, `<= 25` gap tokens), enforces matching internal sentence boundaries (`_segment_punctuation_matches()`), rejects ellipsis gaps crossing sentence/paragraph boundaries or hiding polarity/restrictive terms (`_gap_is_safe()` blocking `not`, `never`, `no`, `only`, `however`, `but`, `although`, `instead`, `prohibited`, `forbidden`, `avoid`, `cannot`, `must`, `may`, and negated contractions), and extracts canonical verbatim source spans directly from `learning_material` (never using fuzzy or semantic matching).
  - `is_question_sufficiently_different()` rejects exact/superficial duplicates; `is_conceptually_aligned()` verifies `preserves_learning_objective == True`, `evidence_verified == True`, and token overlap with the supplied learning material/objective.

---

## 5. SQLite Persistence (`backend/app/models/` & `backend/alembic/versions/`)

Eleven SQLite tables (`alembic==1.13.2`, migrations `001`–`004`):
- Core domain: `organizations`, `users`, `courses`, `scenarios` (with `difficulty`, `learning_material`, server-only `expected_answer`), `decision_branches`, `course_analytics`.
- Learner progress & telemetry: `learner_interactions`, `mastery_progress` (`mastery_state`, `reassessment_attempts_count`, `verified_reassessments`).
- Tutoring & reassessment: `tutoring_sessions`, `tutoring_turns`, `reassessment_attempts` (with unique `submission_idempotency_key`).

---

## 6. Tutoring, Reassessment & Evidence-Based Mastery Rules (`decision_pipeline.py` & `capture.py`)

1. **Initial Decision (`decide`):** Logs `LearnerInteraction`, creates `TutoringSession` + initial tutor turn, and moves `mastery_state` from `Not assessed` → `Developing`. Initial answers **never** establish mastery.
2. **Socratic Tutoring (`reflect`):** Sanitizes input via `model_armor.sanitize_text`, loads prior persisted turns, classifies learner reply (`correct_understanding`, `misconception`, `uncertain`, `irrelevant`, `answer_request`), persists learner + tutor turns, and unlocks reassessment once `>= 1` substantive turn shows progressing/correct understanding or `>= 2` substantive turns occur (`Developing` → `Reassessment required`).
3. **Reassessment (`reassess/start`, `reassess/submit`):** Rejects blank `learner_answer` or `learner_reasoning` with HTTP `422`. Grants `Demonstrated understanding` **only** when:
   - `evaluation_outcome == "demonstrated"`, **and**
   - `conceptual_reasoning_valid == True`, **and**
   - `misconception_corrected == True`, **and**
   - `evidence_verified == True`.

---

## 7. Creator Analytics (`backend/app/telemetry/aggregator.py`)

- `total_learners`: Distinct active `learner_id` across `LearnerInteraction`, assessed `MasteryProgress`, `TutoringSession`, and `ReassessmentAttempt`.
- `reassessment_participation`: Distinct learners with `>= 1` evaluated reassessment divided by `total_learners` (`null` when `0`).
- `demonstrated_understanding_rate`: `MasteryProgress` rows in `"Demonstrated understanding"` divided by all assessed `MasteryProgress` rows (`null` when `0`).
- `misconception_patterns`: Grouped by `TutoringSession.diagnosed_misconception` with occurrence counts, unique learners, evaluated reassessments, and verified corrections—never raw learner text or PII.
- `progress_over_time`: Available (`available = true`) **only** when `>= 2` distinct calendar dates exist in `LearnerInteraction.created_at` / `ReassessmentAttempt.evaluated_at`.
