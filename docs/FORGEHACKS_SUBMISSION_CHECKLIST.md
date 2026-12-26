# ForgeHacks Submission Checklist — MasteryOS

Use this checklist before clicking Submit on ForgeHacks. Items marked **[REQUIRED FROM OWNER]** cannot be completed autonomously without your credentials, accounts, or deployment choice.

---

## 1. Repository & Code Hygiene
- [x] Pre-existing `AgisMastery` baseline (`b89824c` by `KumailQazi`) preserved in Git history and tagged `agismastery-baseline`.
- [x] Standalone `MasteryOS` extraction committed on `main` at `2b9b126` (unused legacy cloud/multimodal/relay/vanilla artifacts excluded).
- [x] Owner attribution (`KumailQazi` / `KumailRaza`) and public derivative redistribution permission notice preserved in `README.md`, `MODIFICATIONS.md`, `docs/FORGEHACKS_SUBMISSION.md`, and app footer.
- [x] No license file added or altered without owner approval.
- [x] No `.env`, API keys, or `.db` files tracked in Git.
- [x] Verified `54` backend tests (`pytest`, including evidence-verification hardening tests), `5` frontend Node tests, Vite production build, and fresh SQLite `alembic upgrade head` (`001`–`004`).
- [ ] **[REQUIRED FROM OWNER]** Review uncommitted evidence-verification and documentation updates (`git status` / `git diff`) and commit them on `main` before pushing publicly (GitHub `noreply` author email is already configured locally on `2b9b126`).

## 2. Live AI, Scope & Compliance Verification
- [x] Confirmed fail-closed `503` behavior when no API key is configured (`LLM_PROVIDER=gemini` default or `openai`).
- [x] Verified **mocked** Gemini and **mocked** OpenAI integrations in automated tests (not live API proof).
- [ ] **[REQUIRED FROM OWNER]** Choose adult-managed live demo provider in untracked `backend/.env`:
  - Option A (recommended for adult-operated demo): `LLM_PROVIDER=openai` with `OPENAI_API_KEY=...` (`OPENAI_MODEL=gpt-4.1-mini`).
  - Option B (adult `18+` testing only; Gemini Developer API prohibits `<18` API Clients): `LLM_PROVIDER=gemini` with `GEMINI_API_KEY=...`.
- [ ] **[REQUIRED FROM OWNER]** Run the full live browser walkthrough (skip/complete onboarding → Scenario #1 → diagnosis → multi-turn tutoring → refresh → reassessment → mastery → Creator Dashboard) with the real API key using synthetic data only (`18+` judges/educators only; do **not** open to `<18` students).

## 3. Public Demo & Deployment Requirements
- [ ] **[REQUIRED FROM OWNER]** Decide whether the submission requires a public hosted URL or local demo video + public GitHub repo per ForgeHacks rules.
- [ ] **[REQUIRED FROM OWNER]** Ensure the GitHub repository URL you submit is public (or accessible to ForgeHacks judges) and points to the branch/commit containing MasteryOS.
- [ ] **[REQUIRED FROM OWNER]** Record the ≤ 3-minute demo video following `docs/FORGEHACKS_DEMO_SCRIPT.md` and upload it as Public or Unlisted (YouTube / Loom / Vimeo).

## 4. ForgeHacks Submission Form Fields
- [ ] **Project Title:** `MasteryOS`
- [ ] **Tagline / Summary:** Copy from `docs/FORGEHACKS_SUBMISSION.md`
- [ ] **Project Description / Story:** Copy from `docs/FORGEHACKS_SUBMISSION.md` (and architecture details from `docs/FORGEHACKS_ARCHITECTURE.md`)
- [ ] **Tech Stack Tags:** `FastAPI`, `React`, `SQLite`, `SQLAlchemy`, `Alembic`, `Google Gemini`, `OpenAI`, `Python`, `Tailwind CSS`, `Vite`
- [ ] **Source Code Repository URL:** Public GitHub URL (with owner attribution to `KumailQazi/AgisMastery`)
- [ ] **Demo Video URL:** Recorded ≤ 3-minute walkthrough URL
- [ ] **Live Demo URL (if required by ForgeHacks):** Deployed frontend/backend URL (or note local reproducibility instructions from `README.md`)
- [ ] **Screenshots / Architecture Diagram:** Capture from running `/`, onboarding modal, `/creator`, and Mermaid diagram in `docs/FORGEHACKS_ARCHITECTURE.md`

## 5. Deadline Check
- **Submission Deadline:** December 27, 2026, 10:00 PM Pakistan time (UTC+05:00).
