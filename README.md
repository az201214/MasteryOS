# MasteryOS

**Evidence-based decision learning platform that diagnoses learner misconceptions, scaffolds understanding through multi-turn Socratic tutoring, verifies conceptual transfer on distinct reassessments, and reports traceable SQLite learning analytics.**

> **Attribution & Redistribution:** MasteryOS is built on top of [**AgisMastery**](https://github.com/KumailQazi/AgisMastery) by **KumailQazi (KumailRaza)** (preserved in Git history at commit `b89824c`, tagged `agismastery-baseline`). Public redistribution of this derivative repository is authorized by the original AgisMastery author.  
> **License Notice:** No `LICENSE` file is present in the original repository; no license has been added or modified.  
> **ForgeHacks December 2026 Scope:** Pre-existing `AgisMastery` (`b89824c`) provided the starter schema, FastAPI layout, regex PII sanitizer (`ModelArmorSanitizer`), and React/Vite scaffold. During **ForgeHacks December 2026**, substantial new engineering was built—P0 SQLite/Alembic schema reconciliation, P1 grounded Gemini misconception diagnosis, P2 persistent multi-turn Socratic tutoring & PII hardening, P3 transfer reassessment & evidence-gated mastery, P4 traceable SQLite Creator Evidence Dashboard, Guided Onboarding, the optional OpenAI provider, and evidence-verification security/reliability hardening—then extracted into this standalone repository at commit `2b9b126`.<br>
> **Audience & Demo Scope:** The current demonstration is intended strictly for **adult judges and educators (`18+`) using synthetic scenario data only**. MasteryOS is **not** ready for under-18 student-facing deployment (see [Current Limitations](#current-limitations)).

---

## Project Overview

Traditional quizzes often equate a single lucky choice or passive completion with understanding. MasteryOS separates **initial attempts** from **verified conceptual mastery**:

1. **Grounded Misconception Diagnosis (P1):** Evaluates a learner's decision and written reasoning against supplied learning material using structured outputs (Google Gemini default via `google-genai`, or optional OpenAI via `httpx`), verifying supporting material quotes server-side and distinguishing `"uncertain"` from `"incorrect"`.
2. **Persistent Multi-Turn Socratic Tutoring (P2):** Guides the learner through persisted multi-turn Socratic dialogue (`TutoringSession` + `TutoringTurn`) without revealing expected answers or inflating mastery scores.
3. **Transfer Reassessment & Evidence-Based Mastery (P3):** Generates a *meaningfully different* transfer scenario aligned with the same learning objective, rejects duplicates/paraphrases and off-objective questions, and grants `"Demonstrated understanding"` **only** when all evidence criteria pass.
4. **Real Creator Evidence Dashboard (P4):** Computes every metric directly from persisted SQLite records with explicit numerators, denominators, sample sizes, empty/small-sample notices, concept-level misconception patterns, and conditional multi-day trends—without learner PII, API keys, or expected answers.
5. **Guided Onboarding & How-to-Use Walkthrough:** Auto-opens a responsive 4-step welcome guide on first visit covering MasteryOS overview, all 6 learner workflow steps, Creator Dashboard metric numerators/denominators, and live API key requirements—with `Back`/`Next`, `Skip Guide`, `Finish`, non-blocking `localStorage` persistence (`masteryos.onboarding.v1`), and a persistent **Help / Guide** button to reopen at any time.

---

## Verified vs. Unverified Status

| Area | Status | Notes |
|---|---|---|
| Core P0–P4 Pipeline & SQLite Schema (11 tables) | Implemented & Mock-Tested | **54 backend `pytest` checks pass** using mocked `genai.Client` and mocked `httpx.post` (does **not** prove live API integration) |
| Frontend React/Vite UI (`ScenarioPlayer`, `TelemetryDashboard`, `OnboardingGuide`, `AdminPage`) | Implemented & Build-Verified | **5 Node tests pass**; `vite build` succeeds |
| Fresh SQLite + Alembic Migrations (`001`–`004`) | Verified | `alembic upgrade head` completes cleanly on fresh SQLite matching all 11 ORM tables |
| Unmocked Startup & Safe Fail-Closed Behavior | Verified | Real `uvicorn` + `vite` startup verified across `/health`, `/`, `/creator`, `/admin`; missing API key returns HTTP `503` without fabricating AI output |
| PII Sanitization (`ModelArmorSanitizer` regex sanitizer) | Implemented & Tested | Redacts emails, phone numbers, SSNs, credit cards before AI calls & DB writes |
| Live Google Gemini & Live OpenAI API Execution | **Unverified (API Key Required)** | Real upstream calls to Gemini and OpenAI remain untested; requires a valid key in `backend/.env` |
| Under-18 Student-Facing Readiness | **Not Ready (`NO-GO`)** | Gemini Developer API prohibits `<18` API Clients; app also lacks age-gating, parental/school consent, ZDR confirmation, and child-safety moderation |
| Scenario Authoring Persistence (`ScenarioBuilder`) | Prototype UI Only | Disabled in MVP; scenarios are seeded in `backend/app/main.py` |

---

## Architecture Overview

- **Frontend (`frontend/`):** React 18, Vite 5, Tailwind CSS, and Recharts. Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`.
  - `App.jsx`, `OnboardingGuide.jsx`, & `onboardingState.js`: Navigation shell, persistent **Help / Guide** button, and 4-step non-blocking onboarding dialog.
  - `ScenarioPlayer.jsx` & `ProgressTracker.jsx`: Learning material display, decision + reasoning submission, grounded diagnosis view, multi-turn tutoring thread, page-refresh restoration (`GET /api/scenarios/{id}/learning-state`), and idempotent transfer reassessment.
  - `TelemetryDashboard.jsx`: Live Creator Evidence Dashboard backed by `GET /api/telemetry/creator-dashboard/{course_id}`.
  - `AdminPage.jsx`: Live runtime overview backed by `GET /api/admin/system-overview` showing `llm_provider`, `llm_model`, `llm_configured`, PII sanitization status, and SQLite counts.
- **Backend (`backend/`):** FastAPI, SQLAlchemy 2.0, Pydantic v2, and SQLite (`sqlite:///./mastery.db` by default).
  - `app/core/config.py`: Configuration including `LLM_PROVIDER` (default `"gemini"`, optional `"openai"`), `GEMINI_*`, and `OPENAI_*` settings.
  - `app/services/decision_pipeline.py`: Shared orchestration for `/decide`, `/reflect`, `/reassess/start`, `/reassess/submit`, `/learning-state`, and `/decisions-armored/{id}/decide-safe`.
  - `app/services/gemini_service.py`: Supports Gemini (`google-genai`, default `gemini-2.5-flash`) and optional OpenAI (`https://api.openai.com/v1/chat/completions` via `httpx` with `to_openai_strict_schema()`), server-side Pydantic validation, quote verification, duplicate/paraphrase detection (`is_question_sufficiently_different`), and objective alignment (`is_conceptually_aligned`).
  - `app/telemetry/aggregator.py`: Traceable SQLite aggregation with `null` rates on empty datasets, small-sample warnings (`n < 5`), and multi-day trend gating (`>= 2` distinct dates).
- **Database Persistence (`SQLite`):** 11 ORM models (`organizations`, `users`, `courses`, `scenarios`, `decision_branches`, `learner_interactions`, `mastery_progress`, `course_analytics`, `tutoring_sessions`, `tutoring_turns`, `reassessment_attempts`) with Alembic migration scripts `001`–`004` in `backend/alembic/versions/`.

See [docs/FORGEHACKS_ARCHITECTURE.md](docs/FORGEHACKS_ARCHITECTURE.md) for detailed diagrams and endpoint contracts.

---

## Local Setup & Run Instructions

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- An adult-managed API key for live AI calls:
  - **Default (`LLM_PROVIDER=gemini`):** `GEMINI_API_KEY` (intended for `18+` adult-only testing)
  - **Optional (`LLM_PROVIDER=openai`):** `OPENAI_API_KEY` (`OPENAI_MODEL=gpt-4.1-mini`, `OPENAI_TIMEOUT_SECONDS=25.0`; adult-managed key for adult-only demo)

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-mvp.txt
copy .env.example .env
```
Edit `backend\.env` and configure either `GEMINI_API_KEY` (default `LLM_PROVIDER=gemini`) or `LLM_PROVIDER=openai` with `OPENAI_API_KEY` (do not commit `.env`).

Optionally run Alembic migrations explicitly against a fresh SQLite DB:
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```
Start the FastAPI backend:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
On startup, `seed_database()` initializes any missing SQLite tables (`mastery.db` by default) and seeds Scenario #1 (*Zero-Trust Launch Governance Standard*) if no scenarios exist.

### 2. Frontend Setup
In a second terminal:
```powershell
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** in your browser:
- `/` — Guided Onboarding (first visit; skippable/reopenable via **Help / Guide**) & Learner Scenario
- `/creator` — Creator Evidence Dashboard
- `/admin` — System Status & Governance Overview

---

## AI Integration & Evidence-Based Mastery Rules

1. **Strict Grounding & Fail-Closed Behavior:** All diagnosis, tutoring, and reassessment calls use strict Pydantic schemas (`google-genai` for Gemini; `to_openai_strict_schema()` + `strict: true` JSON Schema for optional OpenAI) with server-side validation. Missing keys or invalid providers return HTTP `503`, timeouts return `504`, and upstream errors, refusals, or malformed/unaligned outputs return `502` without exposing secrets or falling back to fabricated answers.
2. **Material Evidence Verification:** Returned `evidence_quote` strings are verified server-side using linear-time deterministic token-span matching against `learning_material` (preserving stopwords, negations, signed numbers, decimals, version identifiers, and sentence/paragraph boundaries), bounded same-sentence ellipsis support (`<= 2` internal ellipses, `>= 3` contiguous tokens per segment, `<= 25` gap tokens with no hidden polarity/restrictive terms), exact un-lowercased Unicode character offsets, and canonical source-span extraction—never fuzzy or semantic matching.
3. **Mastery State Machine:**
   - `Not assessed` → `Developing` on initial decision (initial answers never grant mastery).
   - `Developing` → `Reassessment required` after substantive Socratic tutoring turns (tutoring never inflates mastery).
   - `Reassessment required` → `Demonstrated understanding` **only** when a distinct, conceptually aligned transfer reassessment achieves `evaluation_outcome == "demonstrated"`, `conceptual_reasoning_valid == True`, `misconception_corrected == True`, and `evidence_verified == True`.
   - Non-empty answer/reasoning validation (`422`) is kept separate from mastery evaluation, and AI confidence is stored strictly as metadata.

---

## Verification & Testing

### Backend Automated Tests (Mocked Gemini & Mocked OpenAI)
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
Runs **54 tests** covering P0 SQLite boot & Alembic-vs-ORM schema parity, P1 grounded diagnosis & error transparency, P2 PII sanitization & multi-turn persistence, P3 duplicate/paraphrase/off-concept rejection & evidence-gated mastery, P4 SQLite dashboard aggregation, empty datasets, and PII/secret exclusion, P5 optional OpenAI schema normalization, fixed-endpoint `httpx` transport, refusals, timeouts, and secret redaction, and P6 deterministic evidence-verification hardening (ReDoS/whitespace resistance, bounded same-sentence ellipses, signed/versioned numbers, and Unicode offsets). *(Mocked only; does not verify live Gemini or live OpenAI API execution.)*

### Frontend Tests & Production Build
```powershell
cd frontend
node --test tests/scenario_player.test.mjs tests/onboarding_guide.test.mjs
npm run build
```
Runs **5 Node tests** (onboarding navigation/skip/completion/reopen + `ScenarioPlayer`/`TelemetryDashboard` contracts) and builds the production Vite bundle.

---

## Current Limitations

- **Live AI Verification Pending:** Neither `GEMINI_API_KEY` nor `OPENAI_API_KEY` is verified against live upstream APIs yet; without a configured key, AI endpoints return HTTP `503`.
- **Adult-Only Demo Scope (`<18` Not Supported):** Gemini Developer API terms prohibit `<18` API Clients, and MasteryOS does not yet include age-gating, verifiable parental/school consent, Zero Data Retention (`<13` COPPA), or child-safety moderation. The demo uses synthetic workplace data for adult judges/educators only.
- **Single-Course MVP Seed:** Ships with 1 seeded course and 1 seeded scenario (`Zero-Trust Launch Governance Standard`); `ScenarioBuilder` is a disabled prototype preview.
- **Authentication:** Auth endpoints (`/api/auth/*`) exist in the backend, while the MVP learner/creator UI operates directly on seeded `learner_id=1` / `course_id=1` without a login gate.
