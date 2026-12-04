# BriefReady — Agent Workplan, Ownership & Integration Plan

> **Phase Notice:** Pre-build orchestration plan. Execution begins strictly at **Round 2 start: 5 December 2026, 10:00 AM IST** (72-hour build window ending **8 December 2026, 10:00 AM IST**).

---

## 1. Three Parallel Implementation Lanes & 6-Member Mapping

| Lane | Members & Roles | Primary Scope |
| :--- | :--- | :--- |
| **Lane 1: Backend & AI Pipeline** | **Hemanthreddy Daram** (Team Lead + AI Engineer)<br>**Vamsi Krishna Parise** (Backend Engineer) | FastAPI app (`/api/analyze`, `/api/analyze/retry-audit`, `/health`), input guards (`8,000` Unicode code points, `256 KiB` body limit), strict Pydantic v2 schemas (`extra="forbid"`), Python verbatim-phrase + context gate (zero offsets; `Source match failed` vs `Not provided`; `matched_by_context=false` pre-Call-2 downgrade), Call 1 & Call 2 Gemini prompts (`GEMINI_CALL1_MODEL`, `GEMINI_CALL2_MODEL`), downgrade-only audit enforcement (`PreAuditRequirementItem`), HMAC-SHA256 signed `RetrySnapshot` (`RETRY_SNAPSHOT_HMAC_SECRET`, `RETRY_SNAPSHOT_TTL_SECONDS`), deterministic brief builder, bounded retries (at most 2 attempts per call), Render deployment. |
| **Lane 2: Frontend, UX & Highlight Engine** | **Venkata Sai Krishna Gorla** (UX Research & UI Designer)<br>**Pranavi Chitteboyana** (Frontend Engineer)<br>**Balaji Challa** (Frontend Workflow & Integration Engineer) | User flows, greyscale-legible badges, Next.js workspace, `[...rawText].length` code-point counter, browser-native TS UTF-16 span calculator, visible ambiguous-occurrence cue (`matched_by_context=false`) requiring human review, quote cards / inline highlights, editable brief/checklist (`confirmed`, `unverified`, `to_be_confirmed`), clipboard copy, `"UNVERIFIED DRAFT — semantic audit unavailable"` banner + `"Unverified — pending semantic audit"` markers, `"Freelancer-reviewed — client confirmation pending."` local edit overlay preserved across `/api/analyze/retry-audit` merges, cold-start/retry UX, Vercel deployment. |
| **Lane 3: Evaluation, QA, Security & Verifier** | **Devangam Pavan Kumar** (QA, Evaluation, Security & Documentation) + **Independent Verifier Agent** | 20–30 manually labelled fixtures, pytest & failure-mode suite, TS UTF-16 edge-case tests, E2E edit-to-copy & suggestion-isolation tests, prompt-injection & privacy/a11y verification, latency/cost benchmarking, verification sign-off. |

---

## 2. File Ownership Map (Strict Non-Overlapping Boundaries)

**Integration Rule:** Never allow two agents or team members to modify the same file simultaneously. Shared contracts (`docs/api-contract.md`) are frozen in **H0–H8** before parallel coding starts.

| Owner | Exclusive File / Directory Ownership | Must NOT Edit |
| :--- | :--- | :--- |
| **Hemanthreddy Daram (AI + Lead)** | `backend/app/prompts/call1.py`, `backend/app/prompts/call2.py`, `backend/app/services/ai_orchestrator.py`, `backend/app/services/question_policy.py`, `docs/*` (orchestration updates) | `backend/app/routes/*`, `backend/app/validators/*`, `frontend/*`, `tests/fixtures/*` |
| **Vamsi Krishna Parise (Backend)** | `backend/app/main.py`, `backend/app/config.py`, `backend/app/routes/*`, `backend/app/schemas/*`, `backend/app/validators/input_guard.py`, `backend/app/validators/verbatim_gate.py`, `backend/app/services/gemini_client.py`, `backend/app/services/brief_builder.py`, `backend/requirements.txt`, `backend/render.yaml` | `backend/app/prompts/*`, `frontend/*`, `tests/fixtures/*` |
| **Venkata Sai Krishna Gorla (UX/UI)** | `docs/ux-specs.md` (if added in R2), `frontend/src/styles/badges.css`, `frontend/src/components/badges/StatusBadge.tsx`, `frontend/src/components/layout/PrivacyNotice.tsx` | `backend/*`, `frontend/src/lib/*`, `frontend/src/state/*` |
| **Pranavi Chitteboyana (Frontend UI & Spans)** | `frontend/src/lib/spans/utf16Span.ts`, `frontend/src/components/input/RequestInputPanel.tsx`, `frontend/src/components/evidence/SourceHighlightPanel.tsx`, `frontend/src/components/evidence/QuoteCardList.tsx`, `frontend/src/components/findings/FindingsPanel.tsx`, `frontend/src/components/states/StatusBanners.tsx` | `backend/*`, `frontend/src/lib/api/*`, `frontend/src/components/brief/*` |
| **Balaji Challa (Frontend State, Brief & Copy)** | `frontend/src/types/api.ts` (mirrors frozen `api-contract.md`), `frontend/src/lib/api/client.ts`, `frontend/src/state/useWorkspaceStore.ts`, `frontend/src/components/brief/EditableBriefPanel.tsx`, `frontend/src/components/brief/ChecklistPanel.tsx`, `frontend/src/components/brief/SuggestionsPanel.tsx`, `frontend/src/components/brief/QuestionsPanel.tsx`, `frontend/src/lib/copy/formatBriefForClipboard.ts` | `backend/*`, `frontend/src/lib/spans/*`, `frontend/src/components/evidence/*` |
| **Devangam Pavan Kumar (QA, Eval, Security)** | `tests/fixtures/*` (`fixture_schema.json`, `fixtures_01_10.json`, `fixtures_11_20.json`, `fixtures_21_30.json`), `tests/backend/*`, `tests/frontend/*`, `tests/e2e/*`, `docs/benchmark-log.md`, `docs/security-a11y-audit.md` | Application source files under `backend/app/*` and `frontend/src/*` (files defects via orchestrator/lane owners) |

---

## 3. Git Branch & Worktree Strategy

- `main` — Protected integration branch; merges require passing relevant lane tests + Verifier sign-off.
- `contract/m0-v2-freeze` — H0–H8 branch locking `backend/app/schemas/*` and `frontend/src/types/api.ts` to the frozen M0 v2.0 `docs/api-contract.md`. Merged to `main` before parallel coding opens.
- `lane/backend-core` — Vamsi (routes, validators, Gemini HTTP/retry client, brief builder).
- `lane/ai-prompts` — Hemanthreddy (Call 1 & Call 2 prompts, audit merge logic).
- `lane/frontend-ui` — Pranavi & Venkata (components, UTF-16 span engine, greyscale badges).
- `lane/frontend-state` — Balaji (API client, store, editable brief/checklist, copy, Call 2 retry).
- `lane/eval-qa` — Devangam (20–30 fixtures, pytest suite, failure tests, E2E & benchmarks).

---

## 4. Dependency Graph

```text
[Frozen M0 v2.0 docs/api-contract.md (Pre-R2)]
          │
          ▼ (H0–H8 Contract Freeze)
  ┌───────┴────────────────────────┬─────────────────────────────┐
  ▼                                ▼                             ▼
[Vamsi: Pydantic v2 Schemas [Balaji: TS Types (api.ts)    [Devangam: Fixture Schema
 + FastAPI /api/analyze]    + API Client Mock]            + Fixtures 1–10]
  │                                │                             │
  ├──────────────┐                 ├──────────────┐              │
  ▼              ▼                 ▼              ▼              ▼
[Hemanthreddy:  [Vamsi: Verbatim  [Pranavi:      [Balaji:       [Devangam:
 Call 1 & 2      Gate + HMAC +     TS UTF-16      Brief/Copy/    Fixtures 11–30
 Prompts]        Brief Builder]    Spans + UI]    Retry Merge]   + Test Harness]
  │              │                 │              │              │
  └──────┬───────┘                 └──────┬───────┘              │
         ▼                                ▼                      ▼
  [Lane 1 Integration]             [Lane 2 Integration]   [Lane 3 Harness Ready]
         │                                │                      │
         └────────────────┬───────────────┴──────────────────────┘
                          ▼ (H44–H60)
         [Full 20–30 Fixture Run + Failure Suite + Defect Fixes]
                          │
                          ▼ (H60–H72)
         [Vercel + Render Deploy + Pre-Warm Ping + Demo + Logs]
```

---

## 5. Selective Use of the Seven Orchestration Patterns

To avoid unnecessary agent sprawl and coordination overhead, each pattern is applied **only** where it produces concrete engineering value:

1. **Builder + Verifier:** Applied to all high-risk correctness boundaries — Python verbatim gate, Call 2 downgrade-only invariant, TS UTF-16 span resolution, and edit-to-copy sync. The Verifier reads actual source files and executes tests rather than accepting a builder's summary.
2. **Parallel Lanes:** Used for the 3 independent workstreams (Backend/AI, Frontend/UX, Eval/QA) once `contract/m0-v2-freeze` lands on `main`.
3. **Best of N:** Used **exclusively** where deterministic tests can select the winner:
   - Comparing 2–3 Call 1 / Call 2 prompt variants against Fixtures 1–10 on false-Confirmed rate and conflict recall.
   - Comparing TS UTF-16 context-disambiguation strategies against the deterministic Unicode/surrogate/repeated-phrase test suite.
4. **Council of Models:** Used **only** for genuinely uncertain architectural choices (e.g., optimal disambiguation fallback when a repeated phrase has near-identical surrounding context or handling partial Call 2 JSON recovery) — never for routine UI or FastAPI boilerplate.
5. **Specialist Reviewers:** Targeted review passes at **H44** and **H60** covering:
   - *Security:* secret handling, zero DB/logging, prompt-injection delimiting.
   - *UX / Accessibility:* greyscale badge contrast, non-technical error banners, cold-start messaging.
   - *Edge Cases:* emojis, surrogate pairs, negation, modality, repeated phrases.
   - *Code Quality:* shallow functions, zero duplicate validation logic, strict adherence to contract.
6. **Pass Instructions Verbatim:** Whenever delegating to subagents or lane owners, exact user-facing strings and hard invariants (e.g., `"UNVERIFIED DRAFT — semantic audit unavailable"`, `"Unverified — pending semantic audit"`, `"Freelancer-reviewed — client confirmation pending."`, `"Waking analysis service..."`, `"Suggestion — not client-confirmed"`, `"Not provided"` vs `"Source match failed"`, `Confirmed + Vagueness` retention, `PreAuditRequirementItem` snapshot preservation, `matched_by_context = false` pre-Call-2 downgrade to `Unclear` + `Needs human review`, and the 3-status / 3-flag rules) are passed verbatim without paraphrasing.
7. **Super Team Loop (`design -> build -> verify -> review -> fix -> retest`):** Governs each 72-hour milestone block and especially the H44–H60 defect-fixing loop.

---

## 6. 72-Hour Round 2 Execution Plan & First Implementation Tasks

### 6.1 Immediate First Tasks at Round 2 Opening (5 Dec 2026, 10:00 AM IST — `H0–H8`)
1. **Freeze Shared Interfaces (`H0–H4`):**
   - **Vamsi:** Initialize `backend/` FastAPI skeleton (`POST /api/analyze`, `POST /api/analyze/retry-audit`, `GET /health` returning `{"status": "ok"}`), input guards (`8,000` Unicode code points via `len()`, `256 KiB` request-body limit returning `422`), and strict Pydantic v2 schemas (`extra="forbid"`, `PreAuditRequirementItem`, `RequirementItem`, mutually exclusive `DraftBrief`, 1-to-1 `ChecklistEntry`) matching `docs/api-contract.md` (M0 v2.0) verbatim.
   - **Balaji:** Initialize `frontend/` Next.js + Tailwind + shadcn/ui shell, `frontend/src/types/api.ts` matching `docs/api-contract.md` (M0 v2.0) verbatim, `[...rawText].length` code-point counter, and mock `AnalyzeResponse` fixture for parallel UI build.
   - **Hemanthreddy:** Author Call 1 prompt (`backend/app/prompts/call1.py`) returning `verbatim_phrase` + `surrounding_context` only (no offsets, counts, or matching booleans), preserving `Confirmed + Vagueness` for explicit vague requests, plus prioritized questions (`scope`, `cost`, `dependency`, `risk`, `schedule`, `acceptance`).
   - **Devangam:** Create `tests/fixtures/fixture_schema.json` and first 10 labelled fixtures (`fixtures_01_10.json`).
   - **Venkata:** Finalize greyscale-legible badge tokens (`[✓]`, `[?]`, `[∅]`, `[!]`, `[~]`, `[⚑]`, `[+]`).
   - **Pranavi:** Scaffold side-by-side layout shell + input panel with inline `8,000` Unicode code-point guard (`[...rawText].length`).

### 6.2 Subsequent Blocks
- **`H8–H24`:** Vamsi builds `verbatim_gate.py` (enforcing `Source match failed` vs `Not provided`, and for `matched_by_context = false`: adding `Needs human review`, downgrading candidate `Confirmed` to `Unclear` pre-Call-2, and preserving phrase/context), `gemini_client.py` (at most 2 attempts per call, env-configured `GEMINI_CALL1_MODEL` / `GEMINI_CALL2_MODEL`), HMAC-SHA256 `RetrySnapshot` signing/verification (`RETRY_SNAPSHOT_HMAC_SECRET`, `RETRY_SNAPSHOT_TTL_SECONDS = 900`, `raw_text_sha256` binding, `400`/`410`/`422` errors), and `brief_builder.py` (mutually exclusive brief partitions + 1-to-1 checklist); Hemanthreddy builds Call 2 conservative audit prompt (`pass` / `downgrade` on pre-audit `Confirmed` only, blocking upgrades on pre-Call-2 downgraded items) + downgrade-only merger; Pranavi builds quote-card & findings panels + starts `utf16Span.ts`; Devangam authors fixtures 11–20 + `pytest` skeleton.
- **`H24–H44`:** Pranavi wires inline TS UTF-16 highlights, context jump, and visible ambiguous-occurrence UI (`matched_by_context = false`, requiring human review rather than silently picking an occurrence; **H36 fallback gate:** if blocked, retain quote cards + ambiguity cues only); Balaji wires editable brief/checklist/copy sync, `POST /api/analyze/retry-audit` non-destructive merge keyed by `item_id` (preserving `"Freelancer-reviewed — client confirmation pending."` local edits and handling refreshed snapshots on repeated outages), and `"UNVERIFIED DRAFT — semantic audit unavailable"` / `"Unverified — pending semantic audit"` UX; Venkata reviews UX/a11y; Devangam finishes fixtures 21–30 + E2E & failure/HMAC harness.
- **`H44–H60`:** Execute full 20–30 fixture `pytest` suite, TS UTF-16 tests, and failure-mode tests; log latency/cost; run Specialist Reviewers; fix defects and retest (Super Team Loop).
- **`H60–H72`:** Deploy Vercel + Render, verify pre-warm `/health` cold-start behavior, run E2E smoke test on deployed URLs, record demo & test evidence, finalize GitHub disclosures & individual logs.
