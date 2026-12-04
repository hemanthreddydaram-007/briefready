# BriefReady — System Architecture

> **Phase Notice:** Round 1 / Pre-Build Planning Document (created prior to Round 2 start on **5 December 2026, 10:00 AM IST**). No implementation code or executable files exist or are permitted until the official build window opens.
> **Source of Truth:** `boringproblem(1).pdf` (CodeCrafters India 2026 — Team BRUTE FORCE). Do not invent features outside the MVP boundaries defined below.

---

## 1. Product Purpose & MVP Boundaries

**Core Positioning:** BriefReady is an evidence-backed requirements clarification assistant for independent freelancers and small software teams. It converts a single informal client project request (e.g., WhatsApp message, email, or short note) into a structured, human-reviewable draft brief by separating explicitly stated requirements from unclear wording and omitted decisions, detecting contradictions, generating prioritized client questions, and producing an editable deliverables checklist.

### 1.1 In-Scope MVP Boundaries
- Single pasted client request as core input.
- Stateless backend analysis using two Gemini API calls plus deterministic Python validation and deterministic brief assembly.
- Side-by-side original request display with verbatim evidence grounding and browser-native TypeScript UTF-16 highlighting.
- Strict 3-status classification (`Confirmed`, `Unclear`, `Missing`), 3 separate flags (`Conflict`, `Vagueness`, `Needs human review`), and separate non-committal `Suggestion` metadata.
- Impact-ranked, context-relevant client questions topped by active conflicts.
- Manually editable draft brief and deliverables checklist with clipboard copy and `"Freelancer-reviewed — client confirmation pending."` edit tracking.
- Explicit failure UX preserving raw input and manual edits across all error paths.

### 1.2 Explicit Non-Goals (Out of MVP Scope)
- No database, persistent user accounts, saved project history, or mandatory authentication.
- No external integrations (zero WhatsApp, Gmail, Slack, Zoom, or CRM connectors).
- No PM board, Kanban tracker, billing/payment app, or website builder.
- No binding contract generator or autonomous client-messaging agent.
- No automatic call recording, transcription, or post-call answer import.
- No lightweight rules-based NLP fallback when the LLM service is unavailable.
- No local Ollama or Antigravity runtime dependency (Google Antigravity is dev-only).

### 1.3 Human Approval Boundary
BriefReady prepares a clearer working brief and sharper questions, but the **human freelancer remains solely responsible** for confirming requirements with the client and approving final project scope. Freelancer edits never retroactively convert an unconfirmed item into client-confirmed truth; manual edits mark items `"Freelancer-reviewed — client confirmation pending."`

---

## 2. Technology Stack & Deployment Topology

| Layer | Technology | Rationale & Responsibility |
| :--- | :--- | :--- |
| **Frontend & Span Engine** | Next.js + TypeScript | Interactive workspace, manual brief/checklist editing, state preservation, and **all** UTF-16 highlight offset computation natively in browser TypeScript. |
| **UI Styling** | Tailwind CSS + shadcn/ui | Accessible controls, greyscale-distinct borders/weights/text-icon badges, responsive side-by-side layout. |
| **Backend API** | Python + FastAPI + Pydantic | Stateless REST API, payload/length guards, Pydantic schema validation, deterministic verbatim-phrase existence & context check (zero offset math), bounded retries/timeouts, deterministic brief builder. |
| **AI Model** | Gemini API (2 backend calls) | Call 1: untrusted candidate extraction. Call 2: conservative downgrade-only semantic audit. API keys stored strictly in server environment variables. |
| **Testing** | `pytest` + TS unit tests + E2E | 20–30 manually labelled fixtures, failure-mode tests, UTF-16 emoji/surrogate/repeated-span tests, edit-to-copy E2E checks. |
| **Hosting** | Vercel (Frontend) + Render (Backend) | Minimal moving parts; zero DB, auth, or background queue infrastructure. |

### 2.1 Render Cold-Start Mitigation Plan
- Render free-tier instances sleep after idle periods (~15–30s cold start on first request).
- **Client behaviour:** Extended initial request timeout with immediate progress indicator `"Waking analysis service..."`, keeping pasted input intact and offering cancel/retry.
- **Operational mitigation:** Team sends a pre-warm `GET /health` ping before live judging and demos.

---

## 3. Strict Status Taxonomy, Flags & Grounding Rules

Badges use distinct borders, weights, and text icons so every status and flag remains legible in both color and greyscale print.

### 3.1 Three Primary Statuses (Mutually Exclusive)
1. **`[✓] Confirmed`** — Explicitly requested at the stated level of detail; must cite exact Python-verified `verbatim_phrase` + unique `surrounding_context` (`matched_by_context = true`) and pass Call 2 conservative semantic audit. **Do not** downgrade an explicitly requested requirement merely because its implementation details or acceptance criteria are incomplete (`Confirmed` + `Vagueness` is valid, e.g., `"Make it mobile-friendly"` → `Confirmed` + `Vagueness`, while target devices/breakpoints form a separate `Missing` item).
2. **`[?] Unclear`** — Meaning is ambiguous, two statements conflict, source matching failed (`evidence = null`, `evidence_label = "Source match failed"`), repeated-phrase context is ambiguous (`matched_by_context = false`), or Call 2 semantic audit downgraded/was unavailable for a candidate `Confirmed` item.
3. **`[∅] Missing`** — Project-relevant decision is absent from the request. Evidence **must** be `null` with `evidence_label = "Not provided"`. Never invent a quote.

### 3.2 Three Separate Flags (Never Statuses)
1. **`[!] Conflict`** — Shared `conflict_id` linking disagreeing statements. Both conflicting statements take primary status **`Unclear`**, share the same `conflict_summary`, preserve both verbatim phrases, are **excluded** from Confirmed brief scope (rendered under `to_be_confirmed_entries`), and generate a top-priority client question (`is_conflict_question = true`).
2. **`[~] Vagueness`** — Subjective wording or incomplete acceptance criteria/implementation details requiring measurable criteria from the client (may appear alongside `Confirmed` or `Unclear`).
3. **`[⚑] Needs human review`** — Attached when source matching fails (`Source match failed`), repeated-phrase context is ambiguous (`matched_by_context = false`), or Call 2 semantic audit is unavailable/downgraded a claim. On Call 2 outage, all pre-audit `Confirmed` candidates deterministically become `Unclear` + `Needs human review` (`audit_disposition = "unavailable"`).

### 3.3 Separate Non-Committal Metadata
- **`[+] Suggestion`** — Labelled `"Suggestion — not client-confirmed"`. Implementation options (e.g., OTP vs. email/password) kept strictly outside agreed/confirmed scope and never merged into the Confirmed brief or deliverables checklist.

### 3.4 Domain Rules
- **Granularity Rule:** High-level features and implementation choices can differ unless contradictory (e.g., `"login"` is `Confirmed` while auth method is `Unclear`; `"payments"` is `Confirmed` while payment provider is `Unclear`). Never mark unmentioned technologies (e.g., Google OAuth, Razorpay, Stripe, Firebase, AWS, React) as `Confirmed` unless explicitly named in client text.
- **Project-Context Relevance Rule:** Missing decisions and client questions must match the stated project type. Example: do not ask an informational portfolio-site client about payment gateways or refunds unless selling, bookings, or paid services are indicated.
- **Question Prioritization Rule:** Questions are concise, plain-language (non-jargon), and ranked sequentially (`priority_rank = 1..N`) by impact across `scope`, `cost`, `dependency`, `risk`, `schedule`, and `acceptance` — always topped by active conflicts.

---

## 4. End-to-End 9-Step Workflow & 2-LLM-Call Pipeline

```text
[1. Browser Input (Next.js)]
        │  Preserves raw_text & manual edits in client state
        ▼
[2. FastAPI Input Guard (Python)]
        │  <= 8,000 Unicode code points (len() in Python / [...s].length in TS)
        │  <= 256 KiB HTTP body limit; non-empty after trimming (HTTP 422 on failure)
        ▼
[3. Call 1: Candidate Analysis (Gemini 1)]
        │  Untrusted candidate JSON: claims, 3 statuses, missing gaps,
        │  conflicts, vagueness, suggestions, prioritized questions.
        │  Returns verbatim_phrase + surrounding_context ONLY (NO counts, NO offsets).
        ▼
[4. Deterministic Backend Gate (Python)]
        ├─ 4a. Pydantic Schema Gate (ConfigDict extra="forbid")
        │       Validates JSON shape, enums, null rules (Missing -> null / "Not provided"),
        │       unique IDs, cross-references, and conflict-group consistency.
        └─ 4b. Verbatim Phrase & Context Check (NO Python Offsets)
                Verifies exact substring & containment in unnormalized raw_text.
                0 matches -> "Source match failed" + Unclear + Needs human review (never Missing).
                Ambiguous context (matched_by_context = false) -> add Needs human review,
                downgrade candidate Confirmed to Unclear pre-Call-2 (Call 2 cannot upgrade),
                preserve phrase/context (never "Source match failed").
        ▼
[5. Call 2: Conservative Semantic Audit (Gemini 2)]
        │  Safeguard (not proof): receives raw_text + PreAuditRequirementItem list.
        │  INVARIANT: Returns pass or downgrade (with reason) on pre-audit Confirmed ONLY.
        │  NEVER adds/removes items, alters quotes, or upgrades Unclear/Missing.
        │  OUTAGE FALLBACK: Pre-audit Confirmed -> Unclear + Needs human review;
        │  audit_status = "unavailable" + HMAC-SHA256 signed RetrySnapshot (15-min TTL).
        ▼
[6. Deterministic Conflict & Brief Builder (Python)]
        │  Mutually exclusive 1-to-1 partition across confirmed_entries,
        │  unverified_entries, and to_be_confirmed_entries + 1-to-1 checklist.
        │  Outage -> banner "UNVERIFIED DRAFT — semantic audit unavailable",
        │  unverified_entries marked "Unverified — pending semantic audit".
        ▼
[7. Frontend TS UTF-16 Spans, Edit & Copy (Next.js + TS)]
           Computes native browser UTF-16 [start, end) spans; shows visible ambiguity cue
           when matched_by_context = false (never silently picks an occurrence).
           User edits mark item "Freelancer-reviewed — client confirmation pending."
           Retry calls POST /api/analyze/retry-audit (Call 2 only) and merges by item_id.
```

### 4.1 Verbatim Grounding & UTF-16 Span Split (No Python Offsets)
- **Why no Python offsets:** Python strings index by Unicode code points (`UCS-4`), whereas JavaScript/browser DOM ranges index by UTF-16 code units (where emojis and supplementary-plane characters occupy surrogate pairs of length 2). Computing offsets in Python and translating them risks off-by-one/off-by-two highlight corruption on emojis, flags, ZWJ sequences, or CRLF/LF normalization.
- **Architectural Boundary:**
  - Gemini returns exact `verbatim_phrase` + `surrounding_context` only (never character counts, matching booleans, or offsets).
  - Backend Python preserves `raw_text` without Unicode normalization, checks exact substring & containment relationships, calculates `occurrence_count` and `matched_by_context` (true only when `surrounding_context` occurs once in `raw_text` and `verbatim_phrase` occurs once in `surrounding_context`), and performs zero offset math.
  - When `matched_by_context = false`, Python adds `Needs human review`, downgrades candidate `Confirmed` to `Unclear` pre-Call-2 (blocking Call 2 upgrades), preserves `verbatim_phrase` and `surrounding_context`, and does **not** label it `Source match failed`.
  - Frontend TypeScript computes all `[start, end)` highlight spans natively using browser UTF-16 string indexing, visibly flags ambiguous occurrences for human review rather than picking an arbitrary match, and is tested across emojis, surrogate pairs, non-ASCII text, punctuation, newlines, and repeated phrases.

---

## 5. Gemini Prompt Responsibilities

Both Gemini calls treat client text strictly as **untrusted data** inside explicit delimiters (never system instructions).

### 5.1 Call 1 — Candidate Extraction & Triage
- **Inputs:** Delimited untrusted client `raw_text`.
- **Responsibilities:**
  1. Detect stated project type/domain for context relevance.
  2. Extract atomic candidate requirements (`deliverable`, `constraint`, `timeline`, `integration`, `content_asset`, `acceptance`, `other`).
  3. Assign initial candidate status (`Confirmed`, `Unclear`, `Missing`) obeying the Granularity Rule.
  4. Provide exact `verbatim_phrase` and `surrounding_context` copied character-for-character from `raw_text` (or `null` `evidence_candidate` when `Missing`). Never output character offsets, `occurrence_count`, or `matched_by_context`.
  5. Identify candidate `Conflict` pairs (linking opposing claims), `Vagueness` qualifiers (without downgrading explicit requests merely for vague acceptance criteria), and `Needs human review` triggers.
  6. Generate separate non-committal `Suggestion` options (`"Suggestion — not client-confirmed"`).
  7. Generate concise, plain-language, project-relevant `ClientQuestion` items ranked sequentially (`1..N`) by `scope`, `cost`, `dependency`, `risk`, `schedule`, and `acceptance` impact, with conflicts ranked first.
- **Strict Constraint:** Output is treated as **untrusted candidate JSON** and must pass Pydantic + Python Verbatim Gate before becoming `PreAuditRequirementItem` candidates for Call 2.

### 5.2 Call 2 — Conservative Semantic Audit (Safeguard)
- **Inputs:** Delimited untrusted client `raw_text` + the Python-validated `PreAuditRequirementItem` list from Step 4.
- **Responsibilities:**
  1. Check **entailment**: Does `raw_text` actually commit to the claim at the exact same level of detail?
  2. Check **negation**: Did Call 1 miss `"no"`, `"not"`, `"without"`, `"exclude"`, or `"don't"` (e.g., `"do not include payments"` extracted as `"payments"`)?
  3. Check **modality**: Is the wording tentative/conditional (`"maybe"`, `"might"`, `"ideally"`, `"later"`, `"could"`) rather than confirmed?
  4. Check **detail inflation**: Did Call 1 infer an unstated technology, provider, count, or SLA violating the Granularity Rule?
  5. Check **missed conflicts**: Do any candidate claims contradict each other (e.g., `"static brochure site"` vs. `"user accounts and checkout"`)?
- **Strict Constraint (Enforced in Code):** Call 2 returns exactly one decision (`pass` or `downgrade` with reason) per pre-audit `Confirmed` item only. Call 2 must **never** add/remove IDs, alter quotes, invent evidence, change project type, add questions/suggestions, downgrade an explicit request merely because acceptance criteria are vague, or upgrade any `Unclear`/`Missing` item (including items downgraded pre-Call-2 due to `Source match failed` or `matched_by_context = false`). Malformed or incomplete Call 2 output triggers the `"unavailable"` outage fallback.

---

## 6. Responsible Design: Security, Privacy & Safeguards

1. **Layered Safeguards (None Claimed Infallible):**
   - (1) Pydantic validates JSON shape/enums/nulls only (not semantic truth).
   - (2) Python verbatim verification confirms exact phrase existence and context only (never proving entailment or negation).
   - (3) Call 2 conservative semantic audit checks negation, modality, inflation, and conflicts (framed as a safeguard, not a mathematical proof).
   - (4) Mandatory human freelancer review before client confirmation.
2. **Data Minimization, Secrets & Provider Disclosure:**
   - `GEMINI_API_KEY`, `RETRY_SNAPSHOT_HMAC_SECRET`, `GEMINI_CALL1_MODEL`, and `GEMINI_CALL2_MODEL` stay strictly in server-side environment variables; zero persistent DB and zero full-request logging by default in MVP.
   - Stateless `RetrySnapshot` payloads are bound to `SHA256(raw_text UTF-8)` and signed with HMAC-SHA256 (`RETRY_SNAPSHOT_TTL_SECONDS = 900` default); missing/weak HMAC secret fails backend startup rather than disabling verification.
   - Explicit UI disclosure: pasted text is transmitted to the Gemini API; BriefReady does not claim zero provider retention or formal security certification unless verified from provider terms.
   - UI warns users never to paste passwords, payment credentials, or unnecessary personal data.
3. **Prompt Injection Defense:**
   - Client text is delimited as untrusted data, never system instructions.
   - Output from untrusted text must still survive Pydantic schema checks, Python verbatim phrase checks, Call 2 audit, and human review.

---

## 7. Scope Tiers & Contingency Architecture

| Tier | Features | Fallback Trigger & Contingency |
| :--- | :--- | :--- |
| **Tier 1 (Must-ship R2)** | Paste & guards (`8,000` code points / `256 KiB`), original request shown beside findings as **quote cards** with exact cited phrases, Call 1 extraction, Pydantic + Python verbatim check, Call 2 audit (or outage banner + `Unclear` + `Needs human review`), Vagueness flags, Unclear conflict tagging, prioritized questions, editable brief & checklist (`"To be confirmed"` / `"Unverified — pending semantic audit"` markers), clipboard copy. | If Call 2 latency > 20s, timeout, malformed output, or `429` persists after at most 2 total attempts (initial + 1 bounded retry): return `200 OK` with `"UNVERIFIED DRAFT — semantic audit unavailable"`, convert pre-audit `Confirmed` candidates to `Unclear` + `Needs human review`, and return HMAC-signed `RetrySnapshot` for `POST /api/analyze/retry-audit`. |
| **Tier 2 (Should-ship R2)** | Inline TS UTF-16 source-text highlighting (upgrade over Tier 1 quote cards), repeated-phrase context jump, checklist toggle state, greyscale-safe print/export styles, pre-warm ping. | At **H36**, if inline TS highlighting risks delaying integration/testing, ship quote cards only; all 3 statuses, flags, and edits remain intact. |
| **Tier 3 (Stretch / R3)** | Automated browser E2E suite, Markdown/TXT download button, sample-request preset chips, accessibility keyboard-nav polish. | Defer to Round 3 (`11–14 Dec 2026`) if 2 retries are exhausted or core fixture accuracy tests require extra hardening in H44–H60. |

---

## 8. Highest-Risk Technical Decisions

1. **Call 2 Latency / 429 Outage & Partial-Success Recovery:** Running two sequential Gemini calls increases tail latency and rate-limit exposure. Mitigated via bounded attempts (at most 2 per call), deterministic downgrade-to-`Unclear` fallback so Call 1 work is never wasted, and a dedicated HMAC-verified `POST /api/analyze/retry-audit` path that restores `PreAuditRequirementItem` candidates and preserves manual edits in browser state.
2. **Repeated-Phrase & Unicode Span Grounding Without Backend Offsets:** Avoiding Python offsets prevents UTF-16 mismatch bugs, but shifts disambiguation onto `verbatim_phrase` + `surrounding_context` matching in both Python (existence/uniqueness) and TypeScript (UTF-16 index resolution). Mitigated by preserving raw text verbatim (no whitespace normalization before matching) and attaching `Needs human review` whenever context matching is ambiguous.
3. **Preventing Call 1 Detail Inflation & Prompt Injection:** LLMs naturally over-specify (`"login"` -> `"Google OAuth"`) or follow embedded instructions in pasted client messages. Mitigated by strict untrusted-data delimiters, Python verbatim gate, Call 2 downgrade-only audit, and deterministic code enforcement that blocks Call 2 upgrades.
4. **Render Free-Tier Cold Starts During Live Demos:** First request after idle can take 15–30s. Mitigated by extended client timeout with `"Waking analysis service..."` UI, preserved user text, and pre-warm `/health` pings prior to judging.
