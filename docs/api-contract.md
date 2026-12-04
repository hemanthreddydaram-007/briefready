# BriefReady — M0 Frozen API Contract Specification

**Version:** 2.0 (Approved M0 Contract + Clarifications 1 & 2)  
**Status:** Frozen for Round 2 Implementation (`5 December 2026, 10:00 AM IST`)  
**Scope:** API and data-contract design only (zero database, authentication, or external integrations)  

---

## 1. Architecture & Non-Negotiable Contract Principles

BriefReady uses a stateless two-call AI pipeline:

```text
Frontend
   |
   | POST /api/analyze
   v
FastAPI backend
   |
   v
Input validation (code points + body size)
   |
   v
Gemini Call 1 — Candidate extraction
   |
   v
Pydantic schema validation (strict extra=forbid)
   |
   v
Python evidence verification (no offsets)
   |
   v
Gemini Call 2 — Semantic audit (downgrade-only)
   |
   +-----------------------------------+
   |                                   |
   v                                   v
Audit succeeds                     Audit unavailable
   |                                   |
   v                                   v
Deterministic brief                Downgrade candidate
builder                            Confirmed items
   |                                   |
   v                                   v
Verified response                  HMAC-signed retry snapshot
                                       |
                                       v
                                POST /api/analyze/retry-audit
                                       |
                                       v
                                Revalidate snapshot + Gemini Call 2 only
```

### Non-Negotiable Product Rules
1. Primary statuses are exclusively `Confirmed`, `Unclear`, and `Missing`.
2. `Conflict`, `Vagueness`, and `Needs human review` are separate flags, never statuses.
3. Explicitly requested requirements must not be downgraded simply because their implementation details or acceptance criteria are vague (`Confirmed` + `Vagueness` is valid).
4. `Confirmed` and `Unclear` requirements must have source evidence (unless downgraded due to `Source match failed`). `Missing` requirements must not have invented source quotes (`evidence = null`, `evidence_label = "Not provided"`).
5. Python validates data structure and exact phrase/context presence. It does not claim that an exact text match proves semantic correctness.
6. Call 2 may retain (`pass`) or `downgrade` candidate `Confirmed` items. It cannot add requirements, invent evidence, or upgrade an `Unclear`/`Missing` item (including items downgraded pre-Call-2 by Python).
7. The brief builder uses only currently validated `Confirmed` items.
8. `Suggestions` are advisory (`"Suggestion — not client-confirmed"`) and remain strictly outside confirmed scope, the brief, and the checklist.
9. If Call 2 is unavailable, candidate `Confirmed` items become `Unclear` + `Needs human review` with banner `"UNVERIFIED DRAFT — semantic audit unavailable"`.
10. Human review remains mandatory; a completed semantic audit is not a guarantee of correctness.

### Exact Status Semantics

| Primary Status | Meaning | Example |
| :--- | :--- | :--- |
| `Confirmed` | Explicitly requested at the level of detail stated | `"Add login"` → `Confirmed`; `"Make it mobile-friendly"` → `Confirmed` + `Vagueness` |
| `Unclear` | Meaning is ambiguous, statements conflict, or source matching/audit failed | `"Make it handle everything"` → `Unclear`; conflicting claims → both `Unclear` + `Conflict` |
| `Missing` | A required project-relevant decision or detail was not provided | No payment provider or calendar deadline specified → `Missing` |

---

## 2. Endpoints

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/api/analyze` | `POST` | Run input validation, Call 1, Pydantic + Python evidence checks, Call 2, and brief generation. |
| `/api/analyze/retry-audit` | `POST` | Verify signed `retry_snapshot`, revalidate evidence against `raw_text`, and rerun Call 2 only. |
| `/health` | `GET` | Health check and demo pre-warm endpoint. |

### 2.1 `POST /api/analyze`
- **Outcomes:**
  - `200 OK` with `audit_status: "verified"` when both AI calls and validation succeed.
  - `200 OK` with `audit_status: "unavailable"` when Call 1 and Python validation succeed but Call 2 fails (rate limit, timeout, service failure, or malformed Call 2 output). Call 2 failure must not discard a usable Call 1 extraction.
  - Structured HTTP error (`422`, `429`, `502`, `503`, `504`, `500`) when input validation or Call 1 fails.

### 2.2 `POST /api/analyze/retry-audit`
- **Backend execution sequence:**
  1. Validate HTTP body size (`<= 256 KiB`) and request structure (`RetryAuditRequest`).
  2. Verify `retry_snapshot.signature` (HMAC-SHA256, constant-time comparison).
  3. Check `retry_snapshot.snapshot.expires_at` against current UTC server clock.
  4. Recompute `SHA256(raw_text UTF-8)` and compare with `raw_text_sha256`.
  5. Revalidate `pre_audit_candidate_items` schema and source evidence against `raw_text`.
  6. Run **Gemini Call 2 only** (Call 1 must NOT run again).
  7. Return `AnalyzeResponse` preserving the original `request_id` and item IDs.
- **Repeated outage behavior:** If Call 2 fails again during retry, return `200 OK` with `audit_status: "unavailable"` and a refreshed signed `retry_snapshot` without discarding validated candidate data.

### 2.3 `GET /health`
- **Response `200 OK`:** `{ "status": "ok" }`
- Must not expose environment variables, API keys, HMAC secrets, or credentials, and must not call Gemini.

---

## 3. Input and Request Limits (Both POST Endpoints)

| Limit | Rule |
| :--- | :--- |
| Maximum text length | `8,000` Unicode code points |
| Empty / whitespace-only input | Rejected (`422 INPUT_EMPTY`) |
| Maximum HTTP request body | `256 KiB` (`262,144` bytes; `422 REQUEST_BODY_TOO_LARGE`) |
| Content-Type | `application/json` |

### Character-Counting & Raw-Text Preservation Rule
- **Code-point counting:** Both backend and frontend count **Unicode code points**, not UTF-16 code units or grapheme clusters:
  - Python: `len(raw_text)` (and `len(raw_text.strip()) >= 1`)
  - Browser TypeScript: `[...rawText].length` (and `rawText.trim().length >= 1`)
- **No normalization:** `raw_text` must **never** be Unicode-normalized, trimmed internally, or rewritten before evidence matching or SHA-256 hashing.
- **HTTP 422 uniformity:** Invalid JSON/types, empty/whitespace input, `> 8,000` code points, and `> 256 KiB` request bodies all return HTTP `422`.

---

## 4. Enums and Pydantic v2 Data Models

All backend request, internal-gate, snapshot, and response models use `ConfigDict(extra="forbid")` to reject unexpected fields, invalid enum values, and incorrect types.

### 4.1 Enumerations

- **`PrimaryStatus`**: `"Confirmed"` | `"Unclear"` | `"Missing"`
- **`RequirementFlag`**: `"Conflict"` | `"Vagueness"` | `"Needs human review"`
- **`RequirementCategory`**: `"deliverable"` | `"constraint"` | `"timeline"` | `"integration"` | `"content_asset"` | `"acceptance"` | `"other"`
- **`ImpactDimension`**: `"scope"` | `"cost"` | `"dependency"` | `"risk"` | `"schedule"` | `"acceptance"`
- **`AuditStatus`**: `"verified"` | `"unavailable"`
- **`AuditDisposition`**: `"not_applicable"` | `"passed"` | `"downgraded"` | `"unavailable"`
- **`ChecklistState`**: `"confirmed"` | `"unverified"` | `"to_be_confirmed"`
- **`EvidenceLabel`**: `"Not provided"` | `"Source match failed"`
- **`AuditFailureCode`**: `"LLM_RATE_LIMIT"` | `"LLM_TIMEOUT"` | `"LLM_UNAVAILABLE"` | `"LLM_INVALID_OUTPUT"`
- **`BriefEntryMarker`**: `"To be confirmed"` | `"Unverified — pending semantic audit"`

### 4.2 Request & Gemini Call 1 Input Models

- **`AnalyzeRequest`**:
  - `raw_text: str` (Required; non-empty after `.strip()`; `<= 8,000` Unicode code points).
- **`EvidenceCandidate` (Gemini Call 1 output only)**:
  - `verbatim_phrase: str` (Required when evidence is supplied; exact phrase claimed in input).
  - `surrounding_context: str` (Required when evidence is supplied; exact surrounding substring containing the phrase).
  - Gemini must **never** output character offsets, `occurrence_count`, or `matched_by_context`.
- **`Call1CandidateItem`**:
  - `id: str` (non-empty, unique), `category: RequirementCategory`, `summary: str` (non-empty), `status: PrimaryStatus`, `flags: list[RequirementFlag]` (unique), `conflict_id: str | null`, `conflict_summary: str | null`, `unresolved_reason: str | null`, `evidence_candidate: EvidenceCandidate | null` (`null` for `Missing`).
- **`Call1Output`**: `project_type_detected`, `candidate_items`, `suggestions`, `questions`.

### 4.3 Validated Evidence Model & Ambiguous-Context Rule (Clarification 2)

**`EvidenceRef` (Python-validated, zero offsets):**

| Field | Type | Source |
| :--- | :--- | :--- |
| `verbatim_phrase` | `string` | Gemini candidate, verified by Python |
| `surrounding_context` | `string` | Gemini candidate, verified by Python |
| `occurrence_count` | `integer` | Calculated by Python from original `raw_text` (consistent overlapping search) |
| `matched_by_context` | `boolean` | Calculated by Python (`true` iff `surrounding_context` occurs exactly once in `raw_text` AND `verbatim_phrase` occurs exactly once inside `surrounding_context`) |

Python must **never** trust model-supplied counts/booleans and must **never** compute or return character offsets (browser TypeScript calculates native UTF-16 spans).

#### Exact Verification & Ambiguous-Context Rules (Clarification 2)

| Situation | `evidence` | `evidence_label` | Status & Flag Handling |
| :--- | :--- | :--- | :--- |
| Requirement genuinely absent | `null` | `"Not provided"` | `Missing` |
| Source phrase or context failed exact substring/containment matching | `null` | `"Source match failed"` | Downgraded pre-Call-2 to `Unclear` + `"Needs human review"` (`audit_disposition = "not_applicable"`). Never treated as `Missing`. |
| Exact match & unique context (`matched_by_context = true`) | Populated | `null` | `Confirmed` or `Unclear` as appropriate |
| Repeated phrase where context cannot uniquely isolate one occurrence (`matched_by_context = false`) | Populated (`verbatim_phrase` & `surrounding_context` preserved, `matched_by_context = false`) | `null` | 1. Automatically add `"Needs human review"`.<br>2. If candidate `Confirmed`, downgrade to `Unclear` **before Call 2** (`audit_disposition = "not_applicable"`).<br>3. Call 2 must **not** upgrade this item.<br>4. Do **not** use `"Source match failed"` (phrase matched).<br>5. Frontend must visibly show ambiguous occurrence and require human review. |

### 4.4 `PreAuditRequirementItem` & `RequirementItem` (Clarification 1)

**`PreAuditRequirementItem` (stored in `RetrySnapshot.pre_audit_candidate_items`):**  
Has **exactly** the fields of `RequirementItem` **excluding** `audit_disposition` and `audit_note`. It preserves the complete Python-validated pre-Call-2 state (status, flags, conflict metadata, `unresolved_reason`, validated `evidence`, `evidence_label`, and `id`).

| Field | Type | In `PreAuditRequirementItem`? | In `RequirementItem`? |
| :--- | :--- | :---: | :---: |
| `id` | `string` | Yes | Yes |
| `category` | `RequirementCategory` | Yes | Yes |
| `summary` | `string` | Yes | Yes |
| `status` | `PrimaryStatus` | Yes | Yes |
| `flags` | `RequirementFlag[]` | Yes | Yes |
| `conflict_id` | `string \| null` | Yes | Yes |
| `conflict_summary` | `string \| null` | Yes | Yes |
| `unresolved_reason` | `string \| null` | Yes | Yes |
| `evidence` | `EvidenceRef \| null` | Yes | Yes |
| `evidence_label` | `EvidenceLabel \| null` | Yes | Yes |
| `audit_disposition` | `AuditDisposition` | **No** | Yes |
| `audit_note` | `string \| null` | **No** | Yes |

**`audit_disposition` values:**
- `"passed"`: pre-audit `Confirmed` item retained after Call 2.
- `"downgraded"`: pre-audit `Confirmed` item downgraded by Call 2.
- `"unavailable"`: pre-audit `Confirmed` item downgraded because Call 2 could not complete.
- `"not_applicable"`: item was already `Unclear`/`Missing` before Call 2, or was downgraded pre-Call-2 by Python evidence validation (`Source match failed` or `matched_by_context = false`).

### 4.5 `SuggestionItem`, `ClientQuestion`, `BriefEntry`, `ChecklistEntry`, `DraftBrief`

- **`SuggestionItem`**: `id`, `related_item_id` (`string | null`), `label` (`"Suggestion — not client-confirmed"`), `topic`, `options` (`string[]`), `rationale`. Advisory only; excluded from confirmed brief and checklist.
- **`ClientQuestion`**: `id`, `priority_rank` (sequential `1..N`), `question`, `impact_areas` (`ImpactDimension[]`), `related_item_ids` (`string[]`), `is_conflict_question` (`boolean`).
- **`BriefEntry`**: `item_id`, `text`, `source_phrase` (`string | null`), `marker` (`BriefEntryMarker | null`).
- **`ChecklistEntry`**: `item_id`, `label`, `state` (`ChecklistState`: `"confirmed"` | `"unverified"` | `"to_be_confirmed"`). One entry per requirement item (`1-to-1`).
- **`DraftBrief`**:
  - `audit_status: AuditStatus`
  - `banner: string | null` (`null` when verified; `"UNVERIFIED DRAFT — semantic audit unavailable"` when unavailable)
  - `confirmed_entries: BriefEntry[]` (currently `Confirmed` items; `[]` on Call 2 outage)
  - `unverified_entries: BriefEntry[]` (candidate `Confirmed` items downgraded solely due to Call 2 outage; `[]` when verified)
  - `to_be_confirmed_entries: BriefEntry[]` (all other `Unclear` and `Missing` items)
  - `checklist: ChecklistEntry[]`
  - **Mutual Exclusivity:** `confirmed_entries`, `unverified_entries`, and `to_be_confirmed_entries` must be pairwise disjoint, and their union must equal the complete set of `RequirementItem.id`s.

### 4.6 `RetrySnapshot`, `RetrySnapshotEnvelope`, `RetryAuditRequest`, `AnalyzeMeta`, `AnalyzeResponse`

- **`RetrySnapshot`**:
  - `schema_version`: `1`
  - `request_id`: `string`
  - `raw_text_sha256`: 64-char lowercase hex SHA-256 of exact UTF-8 `raw_text`
  - `issued_at`: UTC ISO-8601 timestamp string
  - `expires_at`: UTC ISO-8601 timestamp string
  - `project_type_detected`: `string`
  - `pre_audit_candidate_items`: `PreAuditRequirementItem[]` (all Python-validated items before Call 2, including `Unclear` and `Missing`; only `Confirmed` items are audited by Call 2)
  - `suggestions`: `SuggestionItem[]`
  - `questions`: `ClientQuestion[]`
  - `model_call1`: `string`
  - `call1_latency_ms`: `integer`
- **`RetrySnapshotEnvelope`**: `{ snapshot: RetrySnapshot, signature: string (64-char lowercase hex HMAC-SHA256) }`
- **`RetryAuditRequest`**: `{ raw_text: string, retry_snapshot: RetrySnapshotEnvelope }`
- **`AnalyzeMeta`**: `model_call1`, `model_call2`, `latency_ms` (current request), `call1_latency_ms` (original extraction duration), `call2_latency_ms` (most recent audit attempt), `audit_failure_code` (`AuditFailureCode | null`), `retry_after_seconds` (`int | null`).
- **`AnalyzeResponse`** (returned by both `POST /api/analyze` and `POST /api/analyze/retry-audit`):
  `request_id`, `project_type_detected`, `audit_status`, `warning_banner`, `retry_audit_available`, `retry_snapshot`, `items`, `suggestions`, `questions`, `brief`, `meta`.

---

## 5. Mandatory Pydantic Validation Rules

1. **General:** `extra = "forbid"` on all models; non-empty IDs/strings; unique `RequirementItem.id`, `SuggestionItem.id`, `ClientQuestion.id`; unique `priority_rank` sequential `1..N`; unique flags per item; MVP caps (`<= 60` requirement items, `<= 30` questions, `<= 30` suggestions); strict UTC timestamps and nullability checks.
2. **Evidence & Clarification 2:**
   - `Missing` → `evidence = null`, `evidence_label = "Not provided"`.
   - `Confirmed` → `evidence` populated (`matched_by_context = true`), `evidence_label = null`.
   - `Source match failed` → `status = "Unclear"`, `"Needs human review" in flags`, `evidence = null`, `evidence_label = "Source match failed"`.
   - `matched_by_context = false` → `"Needs human review" in flags`, `status = "Unclear"` (if downgraded pre-Call-2 from candidate `Confirmed`), `evidence` preserved with `matched_by_context = false`, `evidence_label = null`.
3. **Status:** `Confirmed` → `unresolved_reason = null`; `Unclear`/`Missing` → non-empty `unresolved_reason`. Vagueness does not force `Unclear`.
4. **Conflict Consistency:** `"Conflict"` in `flags` requires `status = "Unclear"`, non-null `conflict_id`, non-null `conflict_summary`, `>= 2` items per `conflict_id`, identical `conflict_summary` across the conflict group, and at least one `is_conflict_question = true` referencing that conflict group. Without `"Conflict"`, `conflict_id = null` and `conflict_summary = null`. Both sides retained.
5. **Relationships & Brief Partition:** Every `related_item_ids`, `related_item_id`, `BriefEntry.item_id`, and `ChecklistEntry.item_id` must reference an existing `RequirementItem.id` (no duplicates in `related_item_ids`). Brief collections must partition all `items` 1-to-1; checklist must cover all `items` 1-to-1 with matching `ChecklistState` (`confirmed`, `to_be_confirmed`, or `unverified` for outage-downgraded candidates).

---

## 6. Stateless Retry Snapshot Security & Outage Behavior

- **Signing Secret:** Required server env var `RETRY_SNAPSHOT_HMAC_SECRET` (>= 32 random bytes; backend startup fails closed if missing/short; never exposed to browser/logs/responses).
- **Default TTL:** `RETRY_SNAPSHOT_TTL_SECONDS` (default `900` seconds = 15 minutes).
- **Canonical Signing:** Serialize `snapshot` (including nulls, `sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`, preserving array order) and compute:
  `HMAC_SHA256(secret, "briefready-retry-snapshot:v1\n" + canonical_snapshot)`
- **Verification on `/api/analyze/retry-audit`:** Validate schema (`422`), recompute canonical HMAC and verify via `hmac.compare_digest` (`400 INVALID_RETRY_SNAPSHOT` on mismatch), check UTC expiry (`410 SNAPSHOT_EXPIRED`), verify `SHA256(raw_text UTF-8) == raw_text_sha256` (`400 INVALID_RETRY_SNAPSHOT` on mismatch), and revalidate evidence before running Call 2.
- **Call 2 Failure & Retry:**
  - Use at most **two attempts** per individual Gemini call (initial + 1 bounded retry).
  - If Call 1 succeeds and Call 2 fails, return `200 OK` with `audit_status = "unavailable"`, `warning_banner = "UNVERIFIED DRAFT — semantic audit unavailable"`, `brief.banner = "UNVERIFIED DRAFT — semantic audit unavailable"`, `retry_audit_available = true`, and signed `retry_snapshot`.
  - If retry succeeds, run Call 2 against `PreAuditRequirementItem` candidates (`Confirmed` candidates that pass Call 2 become `Confirmed` with `audit_disposition = "passed"`, preserving original `request_id` and item IDs; `Unclear`/`Missing` pre-audit items cannot be upgraded).
  - If retry fails again, return `200 OK` with `audit_status = "unavailable"` and a refreshed signed `retry_snapshot`.

---

## 7. Frontend Highlighting, Edits & Error Matrix

- **UTF-16 Highlighting:** Frontend computes native UTF-16 `[start, end)` indices from `evidence.verbatim_phrase` and `evidence.surrounding_context`. When `matched_by_context === false`, the UI visibly displays the ambiguous repeated-occurrence warning alongside `[⚑] Needs human review` and lets the freelancer inspect occurrences without silently picking one.
- **Manual Edit Preservation:** Local frontend `editsByItemId` state (`review_badge: "Freelancer-reviewed — client confirmation pending."`) is keyed by `item_id` and re-applied cleanly when `retry-audit` returns updated items/briefs, without falsely marking items client-approved.

### HTTP Error Matrix

```json
{
  "request_id": "req_example_001",
  "error": {
    "code": "LLM_RATE_LIMIT",
    "message": "The analysis service is temporarily busy. Your input and edits are preserved; please retry.",
    "retryable": true,
    "retry_after_seconds": 5,
    "details": {}
  }
}
```

| Scenario | HTTP | Error Code / Behavior | Retryable |
| :--- | :---: | :--- | :--- |
| Empty or whitespace-only input | `422` | `INPUT_EMPTY` | No |
| Input > `8,000` Unicode code points | `422` | `INPUT_TOO_LARGE` | No |
| Request body > `256 KiB` | `422` | `REQUEST_BODY_TOO_LARGE` | No |
| Invalid JSON / schema / snapshot schema | `422` | `INVALID_JSON` / `VALIDATION_ERROR` / `INVALID_RETRY_SNAPSHOT` | No |
| Invalid HMAC or raw-text hash mismatch | `400` | `INVALID_RETRY_SNAPSHOT` | No |
| Expired retry snapshot | `410` | `SNAPSHOT_EXPIRED` | No |
| Gemini Call 1 rate limit (after 1 bounded retry) | `429` | `LLM_RATE_LIMIT` | Yes |
| Gemini Call 1 timeout | `504` | `LLM_TIMEOUT` | Yes |
| Gemini Call 1 unavailable | `503` | `LLM_UNAVAILABLE` | Yes |
| Malformed Call 1 output (after 1 bounded retry) | `502` | `LLM_INVALID_OUTPUT` | Yes |
| Call 2 unavailable after valid Call 1 (initial or retry) | `200` | Degraded `audit_status: "unavailable"` + signed `retry_snapshot` | Yes (via retry-audit) |
| Unexpected backend error | `500` | `INTERNAL_ERROR` | Usually |

---

## 8. Environment Configuration

| Variable | Purpose |
| :--- | :--- |
| `GEMINI_API_KEY` | Gemini API credential (server-only) |
| `GEMINI_CALL1_MODEL` | Configurable model ID for candidate extraction |
| `GEMINI_CALL2_MODEL` | Configurable model ID for semantic audit |
| `RETRY_SNAPSHOT_HMAC_SECRET` | Server-only >= 32-byte HMAC signing key |
| `RETRY_SNAPSHOT_TTL_SECONDS` | Snapshot expiry in seconds (default `900`) |

---

## 9. Contract Examples (Outage + Retry Flow)

### Example A — Initial Request (`POST /api/analyze`)
```json
{
  "raw_text": "Create a mobile-friendly site ASAP."
}
```

### Example B — Call 2 Unavailable Response (`200 OK`, `audit_status: "unavailable"`)
*(Test fixture HMAC computed with non-production secret `briefready-test-only-secret-change-before-deploy-2026` at fixed clock `2026-12-05T00:00:00Z`.)*

```json
{
  "request_id": "req_demo_001",
  "project_type_detected": "Website",
  "audit_status": "unavailable",
  "warning_banner": "UNVERIFIED DRAFT — semantic audit unavailable",
  "retry_audit_available": true,
  "retry_snapshot": {
    "snapshot": {
      "schema_version": 1,
      "request_id": "req_demo_001",
      "raw_text_sha256": "e646fe4ea8a10df6521cb7ebe67ce567b21e0dd299cd4763e47dbe2daee0e6aa",
      "issued_at": "2026-12-05T00:00:00Z",
      "expires_at": "2026-12-05T00:15:00Z",
      "project_type_detected": "Website",
      "pre_audit_candidate_items": [
        {
          "id": "r1",
          "category": "deliverable",
          "summary": "Website build requested",
          "status": "Confirmed",
          "flags": [],
          "conflict_id": null,
          "conflict_summary": null,
          "unresolved_reason": null,
          "evidence": {
            "verbatim_phrase": "site",
            "surrounding_context": "Create a mobile-friendly site ASAP.",
            "occurrence_count": 1,
            "matched_by_context": true
          },
          "evidence_label": null
        },
        {
          "id": "r2",
          "category": "constraint",
          "summary": "Mobile-friendly experience requested; detailed acceptance criteria are unspecified",
          "status": "Confirmed",
          "flags": ["Vagueness"],
          "conflict_id": null,
          "conflict_summary": null,
          "unresolved_reason": null,
          "evidence": {
            "verbatim_phrase": "mobile-friendly",
            "surrounding_context": "Create a mobile-friendly site ASAP.",
            "occurrence_count": 1,
            "matched_by_context": true
          },
          "evidence_label": null
        },
        {
          "id": "r3",
          "category": "timeline",
          "summary": "Urgent delivery requested without a calendar date",
          "status": "Confirmed",
          "flags": ["Vagueness"],
          "conflict_id": null,
          "conflict_summary": null,
          "unresolved_reason": null,
          "evidence": {
            "verbatim_phrase": "ASAP",
            "surrounding_context": "Create a mobile-friendly site ASAP.",
            "occurrence_count": 1,
            "matched_by_context": true
          },
          "evidence_label": null
        },
        {
          "id": "r4",
          "category": "timeline",
          "summary": "Exact delivery date or milestone",
          "status": "Missing",
          "flags": [],
          "conflict_id": null,
          "conflict_summary": null,
          "unresolved_reason": "No calendar date or milestone was supplied.",
          "evidence": null,
          "evidence_label": "Not provided"
        },
        {
          "id": "r5",
          "category": "acceptance",
          "summary": "Target devices, breakpoints, and responsive acceptance criteria",
          "status": "Missing",
          "flags": [],
          "conflict_id": null,
          "conflict_summary": null,
          "unresolved_reason": "The client requested a mobile-friendly site but did not specify target devices, breakpoints, or testable responsive criteria.",
          "evidence": null,
          "evidence_label": "Not provided"
        }
      ],
      "suggestions": [],
      "questions": [
        {
          "id": "q1",
          "priority_rank": 1,
          "question": "What exact date is the site expected to launch?",
          "impact_areas": ["schedule"],
          "related_item_ids": ["r3", "r4"],
          "is_conflict_question": false
        },
        {
          "id": "q2",
          "priority_rank": 2,
          "question": "Which devices and screen widths must be supported, and how will mobile-friendly be accepted?",
          "impact_areas": ["scope", "acceptance"],
          "related_item_ids": ["r2", "r5"],
          "is_conflict_question": false
        }
      ],
      "model_call1": "example-call1-model-from-env",
      "call1_latency_ms": 1300
    },
    "signature": "9962ead42cc523a1b1b2e79879bb4b39bab09fdc2ee88b980c2dc54bfc38cf57"
  },
  "items": [
    {
      "id": "r1",
      "category": "deliverable",
      "summary": "Website build requested",
      "status": "Unclear",
      "flags": ["Needs human review"],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "Semantic audit unavailable; this candidate Confirmed item has not been semantically audited.",
      "evidence": {
        "verbatim_phrase": "site",
        "surrounding_context": "Create a mobile-friendly site ASAP.",
        "occurrence_count": 1,
        "matched_by_context": true
      },
      "evidence_label": null,
      "audit_disposition": "unavailable",
      "audit_note": "Call 2 did not complete; retry audit before treating this item as verified."
    },
    {
      "id": "r2",
      "category": "constraint",
      "summary": "Mobile-friendly experience requested; detailed acceptance criteria are unspecified",
      "status": "Unclear",
      "flags": ["Vagueness", "Needs human review"],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "Semantic audit unavailable; this candidate Confirmed item has not been semantically audited.",
      "evidence": {
        "verbatim_phrase": "mobile-friendly",
        "surrounding_context": "Create a mobile-friendly site ASAP.",
        "occurrence_count": 1,
        "matched_by_context": true
      },
      "evidence_label": null,
      "audit_disposition": "unavailable",
      "audit_note": "Call 2 did not complete; retry audit before treating this item as verified."
    },
    {
      "id": "r3",
      "category": "timeline",
      "summary": "Urgent delivery requested without a calendar date",
      "status": "Unclear",
      "flags": ["Vagueness", "Needs human review"],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "Semantic audit unavailable; this candidate Confirmed item has not been semantically audited.",
      "evidence": {
        "verbatim_phrase": "ASAP",
        "surrounding_context": "Create a mobile-friendly site ASAP.",
        "occurrence_count": 1,
        "matched_by_context": true
      },
      "evidence_label": null,
      "audit_disposition": "unavailable",
      "audit_note": "Call 2 did not complete; retry audit before treating this item as verified."
    },
    {
      "id": "r4",
      "category": "timeline",
      "summary": "Exact delivery date or milestone",
      "status": "Missing",
      "flags": [],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "No calendar date or milestone was supplied.",
      "evidence": null,
      "evidence_label": "Not provided",
      "audit_disposition": "not_applicable",
      "audit_note": null
    },
    {
      "id": "r5",
      "category": "acceptance",
      "summary": "Target devices, breakpoints, and responsive acceptance criteria",
      "status": "Missing",
      "flags": [],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "The client requested a mobile-friendly site but did not specify target devices, breakpoints, or testable responsive criteria.",
      "evidence": null,
      "evidence_label": "Not provided",
      "audit_disposition": "not_applicable",
      "audit_note": null
    }
  ],
  "suggestions": [],
  "questions": [
    {
      "id": "q1",
      "priority_rank": 1,
      "question": "What exact date is the site expected to launch?",
      "impact_areas": ["schedule"],
      "related_item_ids": ["r3", "r4"],
      "is_conflict_question": false
    },
    {
      "id": "q2",
      "priority_rank": 2,
      "question": "Which devices and screen widths must be supported, and how will mobile-friendly be accepted?",
      "impact_areas": ["scope", "acceptance"],
      "related_item_ids": ["r2", "r5"],
      "is_conflict_question": false
    }
  ],
  "brief": {
    "audit_status": "unavailable",
    "banner": "UNVERIFIED DRAFT — semantic audit unavailable",
    "confirmed_entries": [],
    "unverified_entries": [
      { "item_id": "r1", "text": "Website build requested", "source_phrase": "site", "marker": "Unverified — pending semantic audit" },
      { "item_id": "r2", "text": "Mobile-friendly experience requested; detailed acceptance criteria are unspecified", "source_phrase": "mobile-friendly", "marker": "Unverified — pending semantic audit" },
      { "item_id": "r3", "text": "Urgent delivery requested without a calendar date", "source_phrase": "ASAP", "marker": "Unverified — pending semantic audit" }
    ],
    "to_be_confirmed_entries": [
      { "item_id": "r4", "text": "Exact delivery date or milestone", "source_phrase": null, "marker": "To be confirmed" },
      { "item_id": "r5", "text": "Target devices, breakpoints, and responsive acceptance criteria", "source_phrase": null, "marker": "To be confirmed" }
    ],
    "checklist": [
      { "item_id": "r1", "label": "Website build requested", "state": "unverified" },
      { "item_id": "r2", "label": "Mobile-friendly experience", "state": "unverified" },
      { "item_id": "r3", "label": "Urgent delivery request", "state": "unverified" },
      { "item_id": "r4", "label": "Exact delivery date or milestone", "state": "to_be_confirmed" },
      { "item_id": "r5", "label": "Responsive acceptance criteria", "state": "to_be_confirmed" }
    ]
  },
  "meta": {
    "model_call1": "example-call1-model-from-env",
    "model_call2": "example-call2-model-from-env",
    "latency_ms": 6400,
    "call1_latency_ms": 1300,
    "call2_latency_ms": 5000,
    "audit_failure_code": "LLM_TIMEOUT",
    "retry_after_seconds": null
  }
}
```

### Example C — Retry Request (`POST /api/analyze/retry-audit`)
Submits `"raw_text": "Create a mobile-friendly site ASAP."` alongside the exact `retry_snapshot` envelope returned in Example B.

### Example D — Successful Retry Response (`200 OK`, `audit_status: "verified"`)
```json
{
  "request_id": "req_demo_001",
  "project_type_detected": "Website",
  "audit_status": "verified",
  "warning_banner": null,
  "retry_audit_available": false,
  "retry_snapshot": null,
  "items": [
    {
      "id": "r1",
      "category": "deliverable",
      "summary": "Website build requested",
      "status": "Confirmed",
      "flags": [],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": null,
      "evidence": { "verbatim_phrase": "site", "surrounding_context": "Create a mobile-friendly site ASAP.", "occurrence_count": 1, "matched_by_context": true },
      "evidence_label": null,
      "audit_disposition": "passed",
      "audit_note": null
    },
    {
      "id": "r2",
      "category": "constraint",
      "summary": "Mobile-friendly experience requested; detailed acceptance criteria are unspecified",
      "status": "Confirmed",
      "flags": ["Vagueness"],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": null,
      "evidence": { "verbatim_phrase": "mobile-friendly", "surrounding_context": "Create a mobile-friendly site ASAP.", "occurrence_count": 1, "matched_by_context": true },
      "evidence_label": null,
      "audit_disposition": "passed",
      "audit_note": null
    },
    {
      "id": "r3",
      "category": "timeline",
      "summary": "Urgent delivery requested without a calendar date",
      "status": "Confirmed",
      "flags": ["Vagueness"],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": null,
      "evidence": { "verbatim_phrase": "ASAP", "surrounding_context": "Create a mobile-friendly site ASAP.", "occurrence_count": 1, "matched_by_context": true },
      "evidence_label": null,
      "audit_disposition": "passed",
      "audit_note": null
    },
    {
      "id": "r4",
      "category": "timeline",
      "summary": "Exact delivery date or milestone",
      "status": "Missing",
      "flags": [],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "No calendar date or milestone was supplied.",
      "evidence": null,
      "evidence_label": "Not provided",
      "audit_disposition": "not_applicable",
      "audit_note": null
    },
    {
      "id": "r5",
      "category": "acceptance",
      "summary": "Target devices, breakpoints, and responsive acceptance criteria",
      "status": "Missing",
      "flags": [],
      "conflict_id": null,
      "conflict_summary": null,
      "unresolved_reason": "The client requested a mobile-friendly site but did not specify target devices, breakpoints, or testable responsive criteria.",
      "evidence": null,
      "evidence_label": "Not provided",
      "audit_disposition": "not_applicable",
      "audit_note": null
    }
  ],
  "suggestions": [],
  "questions": [
    {
      "id": "q1",
      "priority_rank": 1,
      "question": "What exact date is the site expected to launch?",
      "impact_areas": ["schedule"],
      "related_item_ids": ["r3", "r4"],
      "is_conflict_question": false
    },
    {
      "id": "q2",
      "priority_rank": 2,
      "question": "Which devices and screen widths must be supported, and how will mobile-friendly be accepted?",
      "impact_areas": ["scope", "acceptance"],
      "related_item_ids": ["r2", "r5"],
      "is_conflict_question": false
    }
  ],
  "brief": {
    "audit_status": "verified",
    "banner": null,
    "confirmed_entries": [
      { "item_id": "r1", "text": "Website build requested", "source_phrase": "site", "marker": null },
      { "item_id": "r2", "text": "Mobile-friendly experience requested", "source_phrase": "mobile-friendly", "marker": null },
      { "item_id": "r3", "text": "Urgent delivery requested", "source_phrase": "ASAP", "marker": null }
    ],
    "unverified_entries": [],
    "to_be_confirmed_entries": [
      { "item_id": "r4", "text": "Exact delivery date or milestone", "source_phrase": null, "marker": "To be confirmed" },
      { "item_id": "r5", "text": "Target devices, breakpoints, and responsive acceptance criteria", "source_phrase": null, "marker": "To be confirmed" }
    ],
    "checklist": [
      { "item_id": "r1", "label": "Website build requested", "state": "confirmed" },
      { "item_id": "r2", "label": "Mobile-friendly experience", "state": "confirmed" },
      { "item_id": "r3", "label": "Urgent delivery request", "state": "confirmed" },
      { "item_id": "r4", "label": "Exact delivery date or milestone", "state": "to_be_confirmed" },
      { "item_id": "r5", "label": "Responsive acceptance criteria", "state": "to_be_confirmed" }
    ]
  },
  "meta": {
    "model_call1": "example-call1-model-from-env",
    "model_call2": "example-call2-model-from-env",
    "latency_ms": 950,
    "call1_latency_ms": 1300,
    "call2_latency_ms": 870,
    "audit_failure_code": null,
    "retry_after_seconds": null
  }
}
```
