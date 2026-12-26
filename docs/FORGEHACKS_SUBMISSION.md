# ForgeHacks Project Description — MasteryOS

*(Ready to paste into ForgeHacks submission fields — intended for adult judges/educators `18+` using synthetic demo data; not yet ready for `<18` student-facing deployment)*

---

## Project Name
**MasteryOS**

## One-Line Tagline
Evidence-based AI tutoring that turns initial misconceptions into verified conceptual transfer—never mistaking guesswork or chat turns for mastery.

## Elevator Pitch / Project Description
Most AI study tools either hand out answers immediately or declare "mastery" after a single lucky multiple-choice click or a polite chat reply. **MasteryOS** enforces genuine conceptual understanding across a four-stage, SQLite-persisted learning loop with built-in guided onboarding and configurable structured-output AI backends (Google Gemini default via `google-genai`, or optional OpenAI via `httpx`):

1. **Grounded Misconception Diagnosis:** Learners make a decision in a realistic crisis scenario (*Zero-Trust Launch Governance Standard*) and explain their reasoning. The AI evaluates their response strictly against the supplied learning material, identifies the specific misconception, distinguishes `"uncertain"` from `"incorrect"`, and verifies supporting material quotes server-side via deterministic token-span matching and canonical source-span extraction.
2. **Multi-Turn Socratic Tutoring:** Instead of giving away the answer, MasteryOS persists multi-turn Socratic dialogue (`TutoringSession` and `TutoringTurn`), adapting scaffolding across 5 learner response classifications (`correct_understanding`, `misconception`, `uncertain`, `irrelevant`, `answer_request`) without inflating mastery scores. Full sessions restore cleanly after a page refresh.
3. **Transfer Reassessment & Evidence-Based Mastery:** Once tutoring unlocks verification, MasteryOS generates a *meaningfully different* transfer scenario aligned with the same learning objective—rejecting superficial paraphrases and unrelated off-domain questions. Mastery (`Demonstrated understanding`) is granted **only** when the learner demonstrates corrected reasoning (`evaluation_outcome == "demonstrated"`, `conceptual_reasoning_valid`, `misconception_corrected`, and verified material evidence).
4. **Traceable Creator Evidence Dashboard & Guided Onboarding:** Every metric—total learners, total attempts, reassessment participation, demonstrated understanding rate, state breakdown, concept-level misconception patterns, and multi-day progress—is computed directly from persisted SQLite records with explicit numerators, denominators, sample sizes, and empty/small-sample warnings. Learner PII, API keys, and expected answers are never exposed. A built-in 4-step **Onboarding Guide** (with persistent **Help / Guide** reopen button) walks first-time users and judges through both the learner loop and every dashboard metric denominator.

## What Makes MasteryOS Different
- **Fail-Closed & Privacy-First:** PII (emails, phone numbers, SSNs, credit cards) is redacted before AI calls and database writes. Missing keys or malformed model outputs surface transparent HTTP `503`/`504`/`502` errors rather than fabricated responses.
- **No Fake Analytics:** Empty datasets display `—` (`null` rates) instead of `0%` or `100%`, small cohorts (`n < 5`) display explicit sample-size cautions, and time-series charts appear only when `>= 2` distinct calendar dates exist in SQLite.

## Tech Stack
- **Backend:** FastAPI, SQLAlchemy 2.0, Alembic (`001`–`004`), Pydantic v2, SQLite, `google-genai` (default `gemini-2.5-flash`), optional OpenAI (`gpt-4.1-mini` via fixed `https://api.openai.com/v1` `httpx`)
- **Frontend:** React 18, Vite 5, Tailwind CSS, Recharts, Lucide React
- **Verification Status:** **54 backend tests** (`pytest`) and **5 frontend Node tests** pass using **mocked** AI providers (live Gemini and live OpenAI API execution remain unverified until a valid API key is supplied); Vite production build and fresh SQLite Alembic migrations (`001`–`004`) are verified.

## Scope & Safety Note
The current demonstration is designed for **adult judges and educators (`18+`) using synthetic scenario data only**; age-gating, verifiable parental/school consent, Zero Data Retention (`<13` COPPA), and child-safety moderation are not yet implemented for `<18` student-facing access.

## Attribution, Origin & ForgeHacks December 2026 Scope
- **Pre-existing Baseline (`b89824c`):** Built on top of [**AgisMastery**](https://github.com/KumailQazi/AgisMastery) by **KumailQazi (KumailRaza)** (preserved in Git history at `b89824c`, tagged `agismastery-baseline`), which supplied the starter schema, FastAPI layout, regex PII sanitizer (`ModelArmorSanitizer`), and React/Vite scaffold. Public redistribution of this derivative repository is authorized by the original AgisMastery author. No `LICENSE` file is present in the original repository; none was added.
- **Work Built During ForgeHacks December 2026:** P0 SQLite/Alembic `001`–`004` schema reconciliation, P1 grounded misconception diagnosis with quote verification and uncertainty normalization, P2 persistent multi-turn Socratic tutoring & PII hardening, P3 transfer reassessment with duplicate/alignment checks & 4-criteria mastery gating, P4 traceable SQLite Creator Evidence Dashboard, 4-step Guided Onboarding, the optional OpenAI strict-schema provider, and deterministic evidence-verification hardening.
- **Standalone Extraction (`2b9b126`):** Extracted cleanly into the standalone `MasteryOS` repository with unused legacy cloud/multimodal/relay/vanilla artifacts removed.
