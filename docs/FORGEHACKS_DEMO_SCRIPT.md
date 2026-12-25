# MasteryOS — ForgeHacks Demo Script (≤ 3 Minutes)

**Target Duration:** ~2 minutes 45 seconds  
**Audience & Scope:** Adult judges/educators (`18+`) using synthetic scenario data only  
**Core Narrative:** *Initial misconception → Socratic tutoring → different reassessment → evidence-based mastery → creator analytics*

---

### Preparation Before Recording
1. In untracked `backend/.env`, configure an adult-managed API key for your chosen provider:
   - **Default (`LLM_PROVIDER=gemini`):** `GEMINI_API_KEY=...` (for adult-operated demo only), **or**
   - **Optional (`LLM_PROVIDER=openai`):** `OPENAI_API_KEY=...` with `OPENAI_MODEL=gpt-4.1-mini` and `OPENAI_TIMEOUT_SECONDS=25.0`.
2. Start backend (`uvicorn app.main:app --host 127.0.0.1 --port 8000`) with a clean SQLite database (`mastery.db`) and frontend (`npm run dev` on `http://localhost:5173`).
3. Open two browser tabs:
   - Tab 1: `http://localhost:5173/` (Learner Scenario)
   - Tab 2: `http://localhost:5173/creator` (Creator Evidence Dashboard)

---

### 0:00 – 0:25 | Onboarding Modal, Hook & Initial Misconception
- **On Screen:** Tab 1 (`/`) opens with the **Welcome to MasteryOS** 4-step **Onboarding Guide** modal on first visit.
- **Action:** Briefly highlight the welcome guide and persistent **Help / Guide** button, then click **Skip Guide** (or step quickly and click **Finish**) to enter Scenario #1 cleanly without blocking the app.
- **On Screen:** Show the **Zero-Trust Launch Governance Standard** learning material, **Scenario #1**, and `Mastery Verification State: Not assessed`.
- **Action:** Select the first option (*"Immediately approve the override to preserve client relationship..."*), enter initial reasoning: *"Press deadlines come first so we should ship now and test later"*, and click **Commit Decision & Diagnose Misconception →**.
- **Narration:** *"First-time users get a built-in onboarding walkthrough that can be skipped or reopened anytime from Help. In MasteryOS, learners commit to a decision with their reasoning. PII is redacted, the AI diagnoses the exact misconception against the supplied learning material, and state moves to Developing—never Mastery."*
- **Show on Screen:** `Incorrect — Misconception Detected`, verified verbatim quote from the governance standard, and `Mastery Verification State: Developing`.

### 0:25 – 1:10 | Multi-Turn Socratic Tutoring & Persistence
- **Action:** In **Respond to Tutor**, type a clarifying reply (e.g., *"Skipping the security gate leaves unmonitored vulnerabilities exposed after launch, so we should refuse and escalate to the Incident Commander."*). Click **Send Response to Socratic Tutor**.
- **Narration:** *"Instead of lecturing or revealing an expected answer, the persisted Socratic tutor probes the trade-off across multiple turns and classifies understanding progression without inflating mastery scores."*
- **Action:** Refresh the browser page (`F5` / `Ctrl+R`).
- **Narration:** *"Refreshing the browser restores the entire tutoring session, turns, and unlock state straight from SQLite—and notice the onboarding modal stays dismissed."*
- **Show on Screen:** Restored session turns + **Start Concept Verification Reassessment →** button + `Mastery Verification State: Reassessment required`.

### 1:10 – 2:05 | Different Transfer Reassessment & Evidence-Based Mastery
- **Action:** Click **Start Concept Verification Reassessment →**.
- **Narration:** *"Tutoring alone does not prove mastery. MasteryOS generates a meaningfully different transfer scenario testing the same zero-trust principle—rejecting both superficial paraphrases and off-domain questions."*
- **Action:** Show the new transfer context and question. Fill in **Your Decision / Answer** and **Conceptual Reasoning** applying the zero-trust rule (refuse unverified bypass under deadline pressure, explain unmonitored exposure risk, escalate to Incident Commander). Click **Submit Reassessment Answer →**.
- **Narration:** *"Mastery is granted only when four evidence checks pass together: demonstrated transfer outcome, valid conceptual reasoning, corrected misconception, and verified material evidence—never from text length or confidence alone."*
- **Show on Screen:** `Demonstrated Understanding` badge and `ProgressTracker` updating to **Demonstrated understanding** (`1` Verified).

### 2:05 – 2:45 | Traceable Creator Evidence Dashboard
- **Action:** Switch to Tab 2 (`/creator`) and click **Refresh Evidence**.
- **Narration:** *"On the Creator Evidence Dashboard, every metric comes directly from persisted SQLite rows—no synthetic placeholders, no learner PII, and no expected answers exposed. With one learner so far, MasteryOS explicitly displays the small-sample notice alongside exact numerators and denominators, concept-level misconception patterns, and multi-day trend gating until at least two distinct dates exist."*
- **Closing Line:** *"Initial misconception, Socratic scaffolding, transfer reassessment, evidence-gated mastery, and honest analytics—all backed by SQLite and strict schema validation."*
