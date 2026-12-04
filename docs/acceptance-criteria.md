# BriefReady — Milestone & Release Acceptance Criteria

> **Phase Notice:** Defines objective exit gates for Pre-Build Planning, each Round 2 milestone block (`H0–H72`), Scope Tiers, and Round 3 hardening.

---

## 1. Pre-Build Planning Gate (Round 1 / Before 5 Dec 2026, 10:00 AM IST)

- [x] `docs/architecture.md`, `docs/api-contract.md`, `docs/agent-workplan.md`, `docs/test-strategy.md`, and `docs/acceptance-criteria.md` created and aligned 100% with `boringproblem(1).pdf`.
- [x] Zero implementation code, zero executable source files, and zero prebuilt application features exist in the repository prior to 5 December 2026, 10:00 AM IST.
- [x] No extra features invented beyond MVP boundaries (no DB, no auth, no external connectors, no NLP fallback).

---

## 2. Round 2 Milestone Acceptance Criteria (5 Dec 10:00 AM – 8 Dec 10:00 AM IST)

### Milestone 1 (`H0–H8`): Contract Freeze & Skeletons
- **API Contract Locked:** Pydantic models (`backend/app/schemas/*`) and TypeScript types (`frontend/src/types/api.ts`) match `docs/api-contract.md` field-for-field with zero offset fields.
- **FastAPI Skeleton:** `GET /health` returns `{ "status": "ok" }` (`200 OK`) without leaking env vars or calling Gemini; `POST /api/analyze` and `POST /api/analyze/retry-audit` reject empty (`""` / whitespace), `> 8,000` Unicode code points (`len()` / `[...rawText].length`), and `> 256 KiB` HTTP request bodies with `422` before any Gemini call.
- **Next.js Shell:** Side-by-side workspace renders input box, character counter, and mock findings state.
- **Call 1 Prompt:** Produces valid candidate JSON with exact `verbatim_phrase` + `surrounding_context` (no offsets) on initial smoke inputs.
- **Fixtures 1–10:** `fixture_schema.json` and first 10 manually labelled fixtures committed.

### Milestone 2 (`H8–H24`): Grounding Gate, Call 2 Audit & Quote Cards
- **Python Verbatim Gate:** Passes unit tests verifying:
  - `Confirmed + Vagueness` is preserved for explicit requests with incomplete acceptance criteria.
  - `0` verbatim matches trigger `evidence_label = "Source match failed"` + `Unclear` + `Needs human review` (distinct from `Missing` / `"Not provided"`).
  - Unique `surrounding_context` resolves repeats (`matched_by_context = true`).
  - Ambiguous context (`matched_by_context = false`) attaches `Needs human review`, downgrades candidate `Confirmed` to `Unclear` pre-Call-2 (Call 2 cannot upgrade), preserves phrase/context, and does not use `"Source match failed"`.
  - `Missing` items enforce `evidence = null` and `evidence_label = "Not provided"`.
- **Call 2 Conservative Audit & Pre-Audit State:** `PreAuditRequirementItem` preserves exact pre-Call-2 state (all fields of `RequirementItem` except `audit_disposition` and `audit_note`); mocked upgrades/additions are blocked by deterministic code; valid downgrades transition `Confirmed -> Unclear` + `Needs human review` (`audit_disposition = "downgraded"`).
- **Conflict Builder:** Disagreeing items both receive `status: "Unclear"` + shared `conflict_id`, are excluded from `confirmed_entries`, render `"To be confirmed: <short neutral description of the conflict>"`, and generate a top-priority conflict question.
- **Frontend Quote Cards:** Displays `Confirmed`, `Unclear`, `Missing` + separate flags + isolated `Suggestion` panel from live or mocked API responses.
- **Fixtures 11–20:** Labelled and committed in `tests/fixtures/`.

### Milestone 3 (`H24–H44`): TS UTF-16 Highlights, Edit/Copy Sync & Failure UX
- **Tier 2 Inline Highlights (with H36 Gate):** `utf16Span.ts` highlights exact phrases cleanly across emojis, surrogate pairs, non-ASCII, newlines, and repeated phrases with context jump. *(If unresolved at **H36**, trigger Tier 2 fallback: ship Tier 1 quote cards cleanly without blocking M3/M4.)*
- **Editable Brief & Copy Integrity:**
  - Brief partitions all extracted items `1-to-1` across mutually exclusive `confirmed_entries`, `unverified_entries`, and `to_be_confirmed_entries`; `checklist` covers every item `1-to-1`.
  - Editing any item attaches `"Freelancer-reviewed — client confirmation pending."` without altering its AI audit origin.
  - Clipboard copy outputs clean brief & checklist; `Suggestion — not client-confirmed` items **never** leak into copied scope.
- **Call 2 Outage & Retry UX:** Simulated Call 2 outage returns `200 OK` with banner `"UNVERIFIED DRAFT — semantic audit unavailable"`, downgrades pre-audit `Confirmed` candidates to `Unclear` + `Needs human review` in `unverified_entries` (`"Unverified — pending semantic audit"`), includes HMAC-SHA256 signed `retry_snapshot`, and `Retry` calls `POST /api/analyze/retry-audit` (Call 2 only) while preserving `request_id`, item IDs, raw text, and manual edits (and returning a refreshed signed snapshot if Call 2 fails again).
- **Ambiguous Context UI:** When `matched_by_context = false`, UI visibly flags the ambiguous repeated occurrence for human review instead of silently picking one match.
- **Fixtures 21–30 & Harness:** All 20–30 fixtures and automated failure/UTF-16 test harnesses ready.

### Milestone 4 (`H44–H60`): Benchmark Execution & Defect Fixing
- **Full Fixture Execution:** All 20–30 fixtures executed against the pipeline; latency, API cost, conflict recall, and false-Confirmed rate recorded in `docs/benchmark-log.md`.
- **Internal Pre-Demo Target:** `0` unsupported `Confirmed` items observed across the fixture run (reported honestly with exact run timestamp and conditions).
- **Failure Suite:** All 5 failure scenarios (Gemini 429/timeout, malformed JSON, Call 2 outage, cold-start UI, empty/oversized input) pass `pytest` and frontend verification after final edits.
- **Prompt Injection & Context Relevance:** Portfolio fixtures produce zero payment/refund questions; prompt-injection fixtures produce zero ungrounded `Confirmed` items.

### Milestone 5 (`H60–H72`): Deployment, Cold-Start Check & Demo Freeze
- **Live Hosting:** Frontend live on Vercel, Backend live on Render, CORS and server env vars (`GEMINI_API_KEY`, `GEMINI_CALL1_MODEL`, `GEMINI_CALL2_MODEL`, `RETRY_SNAPSHOT_HMAC_SECRET`, `RETRY_SNAPSHOT_TTL_SECONDS`) configured securely.
- **Cold-Start Verification:** `GET /health` pre-warm ping verified; frontend shows `"Waking analysis service..."` when cold-start delay occurs and keeps user input intact.
- **End-to-End Live Smoke Test:** Complete 9-step journey verified on the deployed production URLs:
  `Paste request -> Analyze -> Extract -> Verify -> Audit -> Highlight -> Generate questions -> Edit brief -> Copy`.
- **Disclosures & Logs:** README / UI privacy disclosure, Gemini data transmission notice, no-PII warning, recorded demo, test evidence, and individual team logs finalized.

---

## 3. Scope Tier Exit & Fallback Rules

| Tier | Exit Criterion | Fallback Trigger |
| :--- | :--- | :--- |
| **Tier 1 (Must-ship R2)** | Full 9-step paste-to-copy workflow works end-to-end with quote cards, 3 statuses (`Confirmed + Vagueness` allowed), 3 flags, isolated Suggestions, Call 2 audit or outage fallback, HMAC-signed retry, and preserved edits. | If Call 2 latency > `20s`, timeout, malformed output, or `429` persists after at most `2` total attempts -> return `200 OK` with `"UNVERIFIED DRAFT — semantic audit unavailable"` (`Unclear` + `Needs human review`) and signed `retry_snapshot`. |
| **Tier 2 (Should-ship R2)** | Inline TS UTF-16 highlighting, repeated-phrase context jump, checklist toggle state, greyscale-safe print styles, pre-warm ping. | At **H36**, revert to Tier 1 quote cards if inline highlighting causes span/DOM instability; all 3 statuses and edits remain intact. |
| **Tier 3 (Stretch / R3)** | Automated browser E2E suite, Markdown/TXT download button, sample-request preset chips, full keyboard-nav polish. | Defer to **Round 3 (11–14 Dec 2026)** if retries/accuracy hardening consume `H44–H60`. |

---

## 4. Round 3 Exit Criteria (11 Dec – 14 Dec 2026, 11:59 PM IST)
- Edge-case hardening completed (complex emoji ZWJ sequences, repeated spans, rate-limit recovery).
- Optional peer usability observation completed (Venkata) and actionable UX/a11y fixes verified.
- Final security, privacy, greyscale-legibility, and accessibility audit signed off (Devangam).
- Production demo, clean documentation, verified test logs, and individual submission logs finalized.
