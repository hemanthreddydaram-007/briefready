"""Integration, failure-path, brief-correctness, and security tests for M2 Phase 2 endpoints and orchestrator."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.contract import (  # noqa: E402
    MAX_INPUT_CODE_POINTS,
    UNVERIFIED_BANNER_TEXT,
    AnalyzeResponse,
    AuditDisposition,
    AuditFailureCode,
    AuditStatus,
    BriefEntryMarker,
    Call1Output,
    Call2AuditOutput,
    ChecklistState,
    ClientQuestion,
    EvidenceLabel,
    EvidenceRef,
    ImpactDimension,
    PrimaryStatus,
    RequirementCategory,
    RequirementFlag,
    RequirementItem,
    RetryAuditRequest,
    RetrySnapshot,
    RetrySnapshotEnvelope,
)
from app.schemas.errors import ErrorCode, ErrorResponse  # noqa: E402
from app.services.ai_orchestrator import analyze_request, retry_semantic_audit  # noqa: E402
from app.services.brief_builder import build_draft_brief, rank_questions  # noqa: E402
from app.services.gemini_client import GeminiClient  # noqa: E402

VALID_TEST_HMAC_SECRET = "briefready-test-only-secret-change-before-deploy-2026"
FAKE_GEMINI_API_KEY = "AIzaSyFakeSecretValueNeverLeak987654321"
CANONICAL_PREFIX = "briefready-retry-snapshot:v1\n"

HAPPY_RAW_TEXT = (
    "Build a purely static brochure website with no backend. "
    "Also users must register and pay online. "
    "Create a mobile-friendly site and maybe add dark mode. "
    "Need fast search. Reminder: Need fast search."
)


def _make_settings(*, ttl_seconds: int = 900) -> Settings:
    """Create isolated backend Settings for endpoint and orchestrator tests."""
    return Settings(
        _env_file=None,
        retry_snapshot_hmac_secret=VALID_TEST_HMAC_SECRET,
        retry_snapshot_ttl_seconds=ttl_seconds,
        gemini_api_key=FAKE_GEMINI_API_KEY,
        gemini_call1_model="gemini-2.5-flash",
        gemini_call2_model="gemini-2.5-flash",
    )


class _RateLimitError(Exception):
    """Simulated HTTP 429 RESOURCE_EXHAUSTED error with Retry-After header."""

    def __init__(self, retry_after: str = "7") -> None:
        super().__init__("429 RESOURCE_EXHAUSTED: Rate limit exceeded")
        self.code = 429
        self.status_code = 429
        self.status = "RESOURCE_EXHAUSTED"
        self.response = SimpleNamespace(headers={"Retry-After": retry_after})


class _ServiceUnavailableError(Exception):
    """Simulated HTTP 503 UNAVAILABLE error."""

    def __init__(self) -> None:
        super().__init__("503 UNAVAILABLE: Service temporarily unavailable")
        self.code = 503
        self.status_code = 503
        self.status = "UNAVAILABLE"


class _DualCallFakeModels:
    """Fake SDK models namespace tracking Call 1 and Call 2 invocations separately."""

    def __init__(self, call1_handler: Any, call2_handler: Any) -> None:
        self._call1_handler = call1_handler
        self._call2_handler = call2_handler
        self.call1_calls: list[dict[str, Any]] = []
        self.call2_calls: list[dict[str, Any]] = []

    def reset_counts(self) -> None:
        self.call1_calls.clear()
        self.call2_calls.clear()

    def generate_content(self, *args: Any, **kwargs: Any) -> Any:
        config = kwargs.get("config")
        assert getattr(config, "response_schema", None) is None
        json_schema = getattr(config, "response_json_schema", None)
        props = json_schema.get("properties", {}) if isinstance(json_schema, dict) else {}
        if "candidate_items" in props:
            self.call1_calls.append({"args": args, "kwargs": kwargs})
            return self._call1_handler(len(self.call1_calls), *args, **kwargs)
        if "audits" in props:
            self.call2_calls.append({"args": args, "kwargs": kwargs})
            return self._call2_handler(len(self.call2_calls), *args, **kwargs)

        sys_inst = str(getattr(config, "system_instruction", "") or "")
        if "Call 1" in sys_inst:
            self.call1_calls.append({"args": args, "kwargs": kwargs})
            return self._call1_handler(len(self.call1_calls), *args, **kwargs)
        if "Call 2" in sys_inst:
            self.call2_calls.append({"args": args, "kwargs": kwargs})
            return self._call2_handler(len(self.call2_calls), *args, **kwargs)
        raise AssertionError(f"Unexpected Gemini config passed to GeminiClient: {config!r}")


class _DualCallFakeSDK:
    """Fake Gemini SDK client exposing `.models` for Call 1 and Call 2 tests."""

    def __init__(self, call1_handler: Any, call2_handler: Any) -> None:
        self.models = _DualCallFakeModels(call1_handler, call2_handler)


def _create_mocked_app(
    call1_handler: Any,
    call2_handler: Any,
    *,
    ttl_seconds: int = 900,
) -> tuple[Any, _DualCallFakeSDK, Settings]:
    """Create FastAPI app with an injected mocked GeminiClient on app.state."""
    settings = _make_settings(ttl_seconds=ttl_seconds)
    app = create_app(settings)
    fake_sdk = _DualCallFakeSDK(call1_handler, call2_handler)
    app.state.gemini_client = GeminiClient(
        settings,
        sdk_client=fake_sdk,
        sleep_fn=lambda _: None,
        max_attempts=2,
    )
    return app, fake_sdk, settings


def _happy_call1_payload() -> dict[str, Any]:
    """Build a realistic Call1Output payload covering Confirmed, Vagueness, Conflict, Missing, and ambiguous text."""
    return {
        "project_type_detected": "Website",
        "candidate_items": [
            {
                "id": "r1",
                "category": "constraint",
                "summary": "Purely static brochure website with no backend",
                "status": "Unclear",
                "flags": ["Conflict"],
                "conflict_id": "conf_arch",
                "conflict_summary": "Static brochure site with no backend vs. user registration and online payment",
                "unresolved_reason": "Conflicts with user registration and online payment.",
                "evidence_candidate": {
                    "verbatim_phrase": "purely static brochure website with no backend",
                    "surrounding_context": "Build a purely static brochure website with no backend.",
                },
            },
            {
                "id": "r2",
                "category": "deliverable",
                "summary": "User registration and online payment",
                "status": "Unclear",
                "flags": ["Conflict"],
                "conflict_id": "conf_arch",
                "conflict_summary": "Static brochure site with no backend vs. user registration and online payment",
                "unresolved_reason": "Conflicts with static brochure website constraint.",
                "evidence_candidate": {
                    "verbatim_phrase": "register and pay online",
                    "surrounding_context": "Also users must register and pay online.",
                },
            },
            {
                "id": "r3",
                "category": "deliverable",
                "summary": "Website build requested",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "site",
                    "surrounding_context": "Create a mobile-friendly site and maybe add dark mode.",
                },
            },
            {
                "id": "r4",
                "category": "constraint",
                "summary": "Mobile-friendly layout without specific breakpoints",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "mobile-friendly",
                    "surrounding_context": "Create a mobile-friendly site and maybe add dark mode.",
                },
            },
            {
                "id": "r5",
                "category": "deliverable",
                "summary": "Dark mode theme",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "maybe add dark mode",
                    "surrounding_context": "Create a mobile-friendly site and maybe add dark mode.",
                },
            },
            {
                "id": "r6",
                "category": "timeline",
                "summary": "Target launch date",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No calendar launch date was provided.",
                "evidence_candidate": None,
            },
            {
                "id": "r7",
                "category": "deliverable",
                "summary": "Fast search capability",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "fast search",
                    "surrounding_context": "Need fast search.",
                },
            },
        ],
        "suggestions": [
            {
                "id": "s1",
                "related_item_id": "r4",
                "label": "Suggestion \u2014 not client-confirmed",
                "topic": "Responsive breakpoints",
                "options": ["375px mobile, 768px tablet, 1280px desktop"],
                "rationale": "Defines testable responsive targets.",
            }
        ],
        "questions": [
            {
                "id": "q_non_conflict",
                "priority_rank": 1,
                "question": "What target launch date are you aiming for?",
                "impact_areas": ["schedule"],
                "related_item_ids": ["r6"],
                "is_conflict_question": False,
            },
            {
                "id": "q_conflict",
                "priority_rank": 2,
                "question": "Should this be a purely static brochure site or support user accounts and online payments?",
                "impact_areas": ["scope", "cost"],
                "related_item_ids": ["r1", "r2"],
                "is_conflict_question": True,
            },
        ],
    }


def _happy_call2_payload() -> dict[str, Any]:
    """Call 2 audit payload passing r3/r4 and downgrading tentative r5 ('maybe add dark mode')."""
    return {
        "audits": [
            {
                "item_id": "r3",
                "decision": "PASS",
                "reason": "Explicitly requested website deliverable.",
                "conflict_id": None,
            },
            {
                "item_id": "r4",
                "decision": "PASS",
                "reason": "Explicitly requested mobile-friendly constraint (Vagueness preserved).",
                "conflict_id": None,
            },
            {
                "item_id": "r5",
                "decision": "DOWNGRADE",
                "reason": "Tentative wording ('maybe') is not a confirmed commitment.",
                "conflict_id": None,
            },
        ],
        "conflict_pairs": [],
    }


def _simple_call1_payload() -> dict[str, Any]:
    """Minimal Call1Output matching Example A/B for outage and retry-audit tests."""
    return {
        "project_type_detected": "Website",
        "candidate_items": [
            {
                "id": "r1",
                "category": "deliverable",
                "summary": "Website build requested",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "site",
                    "surrounding_context": "Create a mobile-friendly site ASAP.",
                },
            },
            {
                "id": "r2",
                "category": "constraint",
                "summary": "Mobile-friendly experience requested",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "mobile-friendly",
                    "surrounding_context": "Create a mobile-friendly site ASAP.",
                },
            },
            {
                "id": "r3",
                "category": "timeline",
                "summary": "Exact delivery date or milestone",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No calendar date was supplied.",
                "evidence_candidate": None,
            },
        ],
        "suggestions": [
            {
                "id": "s1",
                "related_item_id": "r2",
                "label": "Suggestion \u2014 not client-confirmed",
                "topic": "Viewport breakpoints",
                "options": ["375px and 1280px"],
                "rationale": "Clarifies responsive testing scope.",
            }
        ],
        "questions": [
            {
                "id": "q1",
                "priority_rank": 1,
                "question": "What exact launch date do you need?",
                "impact_areas": ["schedule"],
                "related_item_ids": ["r3"],
                "is_conflict_question": False,
            }
        ],
    }


def _simple_call2_payload() -> dict[str, Any]:
    """Call 2 PASS decisions for _simple_call1_payload Confirmed items."""
    return {
        "audits": [
            {"item_id": "r1", "decision": "PASS", "reason": "Explicit site request.", "conflict_id": None},
            {
                "item_id": "r2",
                "decision": "PASS",
                "reason": "Explicit mobile-friendly constraint.",
                "conflict_id": None,
            },
        ],
        "conflict_pairs": [],
    }


def _assert_zero_offsets_and_no_secret_leaks(payload_dict: dict[str, Any], raw_body: str) -> None:
    """Assert response contains zero backend character offsets and zero secret leaks."""
    forbidden_keys = {"start_offset", "end_offset", "offset", "offsets", "utf16_start", "utf16_end"}

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                assert k not in forbidden_keys
                _walk(v)
        elif isinstance(node, list):
            for elem in node:
                _walk(elem)

    _walk(payload_dict)
    assert VALID_TEST_HMAC_SECRET not in raw_body
    assert FAKE_GEMINI_API_KEY not in raw_body
    assert "Traceback (most recent call last)" not in raw_body


def _sign_canonical_snapshot_dict(snapshot_dict: dict[str, Any], secret: str = VALID_TEST_HMAC_SECRET) -> str:
    """Compute canonical HMAC-SHA256 signature for constructing signed test fixtures."""
    canonical = json.dumps(snapshot_dict, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    msg = f"{CANONICAL_PREFIX}{canonical}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# 1. Brief Builder Unit Tests
# ---------------------------------------------------------------------------


def test_rank_questions_places_conflict_questions_first_with_sequential_ranks() -> None:
    """rank_questions moves conflict questions ahead of non-conflict questions and numbers 1..N."""
    items = [
        RequirementItem(
            id="r1",
            category=RequirementCategory.CONSTRAINT,
            summary="Static site",
            status=PrimaryStatus.UNCLEAR,
            flags=[RequirementFlag.CONFLICT],
            conflict_id="c1",
            conflict_summary="Static vs accounts",
            unresolved_reason="Conflicts with user accounts.",
            evidence=EvidenceRef(
                verbatim_phrase="static",
                surrounding_context="Build a static site.",
                occurrence_count=1,
                matched_by_context=True,
            ),
            evidence_label=None,
            audit_disposition=AuditDisposition.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="r2",
            category=RequirementCategory.DELIVERABLE,
            summary="User accounts",
            status=PrimaryStatus.UNCLEAR,
            flags=[RequirementFlag.CONFLICT],
            conflict_id="c1",
            conflict_summary="Static vs accounts",
            unresolved_reason="Conflicts with static site.",
            evidence=EvidenceRef(
                verbatim_phrase="accounts",
                surrounding_context="Need user accounts.",
                occurrence_count=1,
                matched_by_context=True,
            ),
            evidence_label=None,
            audit_disposition=AuditDisposition.NOT_APPLICABLE,
        ),
        RequirementItem(
            id="r3",
            category=RequirementCategory.TIMELINE,
            summary="Launch date",
            status=PrimaryStatus.MISSING,
            flags=[],
            unresolved_reason="No deadline provided.",
            evidence=None,
            evidence_label=EvidenceLabel.NOT_PROVIDED,
            audit_disposition=AuditDisposition.NOT_APPLICABLE,
        ),
    ]
    questions = [
        ClientQuestion(
            id="q_sched",
            priority_rank=1,
            question="What is the launch date?",
            impact_areas=[ImpactDimension.SCHEDULE],
            related_item_ids=["r3"],
            is_conflict_question=False,
        ),
        ClientQuestion(
            id="q_conf",
            priority_rank=2,
            question="Should the site be static or support user accounts?",
            impact_areas=[ImpactDimension.SCOPE],
            related_item_ids=["r1", "r2"],
            is_conflict_question=True,
        ),
    ]

    ranked = rank_questions(questions, items)
    assert [q.id for q in ranked] == ["q_conf", "q_sched"]
    assert [q.priority_rank for q in ranked] == [1, 2]
    assert ranked[0].is_conflict_question is True


def test_build_draft_brief_partitions_verified_and_unavailable_states_1_to_1() -> None:
    """build_draft_brief produces mutually exclusive 1-to-1 brief entries and checklist for both audit states."""
    verified_items = [
        RequirementItem(
            id="r1",
            category=RequirementCategory.DELIVERABLE,
            summary="Website build",
            status=PrimaryStatus.CONFIRMED,
            flags=[],
            evidence=EvidenceRef(
                verbatim_phrase="website",
                surrounding_context="Build a website.",
                occurrence_count=1,
                matched_by_context=True,
            ),
            evidence_label=None,
            audit_disposition=AuditDisposition.PASSED,
        ),
        RequirementItem(
            id="r2",
            category=RequirementCategory.TIMELINE,
            summary="Launch date",
            status=PrimaryStatus.MISSING,
            flags=[],
            unresolved_reason="No date provided.",
            evidence=None,
            evidence_label=EvidenceLabel.NOT_PROVIDED,
            audit_disposition=AuditDisposition.NOT_APPLICABLE,
        ),
    ]
    verified_brief = build_draft_brief(verified_items, AuditStatus.VERIFIED)
    assert verified_brief.audit_status == AuditStatus.VERIFIED
    assert verified_brief.banner is None
    assert [e.item_id for e in verified_brief.confirmed_entries] == ["r1"]
    assert verified_brief.confirmed_entries[0].marker is None
    assert verified_brief.unverified_entries == []
    assert [e.item_id for e in verified_brief.to_be_confirmed_entries] == ["r2"]
    assert verified_brief.to_be_confirmed_entries[0].marker == BriefEntryMarker.TO_BE_CONFIRMED
    assert {c.item_id: c.state for c in verified_brief.checklist} == {
        "r1": ChecklistState.CONFIRMED,
        "r2": ChecklistState.TO_BE_CONFIRMED,
    }

    unavailable_items = [
        RequirementItem(
            id="r1",
            category=RequirementCategory.DELIVERABLE,
            summary="Website build",
            status=PrimaryStatus.UNCLEAR,
            flags=[RequirementFlag.NEEDS_HUMAN_REVIEW],
            unresolved_reason="Semantic audit unavailable.",
            evidence=EvidenceRef(
                verbatim_phrase="website",
                surrounding_context="Build a website.",
                occurrence_count=1,
                matched_by_context=True,
            ),
            evidence_label=None,
            audit_disposition=AuditDisposition.UNAVAILABLE,
            audit_note="Call 2 did not complete.",
        ),
        verified_items[1],
    ]
    unavailable_brief = build_draft_brief(unavailable_items, AuditStatus.UNAVAILABLE)
    assert unavailable_brief.audit_status == AuditStatus.UNAVAILABLE
    assert unavailable_brief.banner == UNVERIFIED_BANNER_TEXT
    assert unavailable_brief.confirmed_entries == []
    assert [e.item_id for e in unavailable_brief.unverified_entries] == ["r1"]
    assert unavailable_brief.unverified_entries[0].marker == BriefEntryMarker.UNVERIFIED_PENDING_AUDIT
    assert [e.item_id for e in unavailable_brief.to_be_confirmed_entries] == ["r2"]
    assert {c.item_id: c.state for c in unavailable_brief.checklist} == {
        "r1": ChecklistState.UNVERIFIED,
        "r2": ChecklistState.TO_BE_CONFIRMED,
    }


# ---------------------------------------------------------------------------
# 2. Happy Path POST /api/analyze & Direct Orchestrator
# ---------------------------------------------------------------------------


def test_post_analyze_happy_path_verified_brief_conflicts_and_suggestion_isolation() -> None:
    """POST /api/analyze returns verified 200 AnalyzeResponse with Confirmed-only brief, conflict-first questions, and isolated suggestions."""
    app, fake_sdk, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_happy_call1_payload())),
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_happy_call2_payload())),
    )
    client = TestClient(app)

    response = client.post("/api/analyze", json={"raw_text": HAPPY_RAW_TEXT})

    assert response.status_code == 200
    assert len(fake_sdk.models.call1_calls) == 1
    assert len(fake_sdk.models.call2_calls) == 1

    body = response.json()
    _assert_zero_offsets_and_no_secret_leaks(body, response.text)
    parsed = AnalyzeResponse.model_validate(body)

    assert parsed.audit_status == AuditStatus.VERIFIED
    assert parsed.warning_banner is None
    assert parsed.retry_audit_available is False
    assert parsed.retry_snapshot is None

    by_id = {item.id: item for item in parsed.items}
    assert by_id["r3"].status == PrimaryStatus.CONFIRMED
    assert by_id["r3"].audit_disposition == AuditDisposition.PASSED
    assert by_id["r4"].status == PrimaryStatus.CONFIRMED
    assert by_id["r4"].flags == [RequirementFlag.VAGUENESS]
    assert by_id["r4"].audit_disposition == AuditDisposition.PASSED

    # Tentative r5 downgraded by Call 2
    assert by_id["r5"].status == PrimaryStatus.UNCLEAR
    assert RequirementFlag.NEEDS_HUMAN_REVIEW in by_id["r5"].flags
    assert by_id["r5"].audit_disposition == AuditDisposition.DOWNGRADED

    # Ambiguous r7 downgraded by Python gate pre-Call-2
    assert by_id["r7"].status == PrimaryStatus.UNCLEAR
    assert RequirementFlag.NEEDS_HUMAN_REVIEW in by_id["r7"].flags
    assert by_id["r7"].evidence is not None and by_id["r7"].evidence.matched_by_context is False
    assert by_id["r7"].audit_disposition == AuditDisposition.NOT_APPLICABLE

    # Brief partitions
    assert parsed.brief.audit_status == AuditStatus.VERIFIED
    assert parsed.brief.banner is None
    assert parsed.brief.unverified_entries == []
    assert {e.item_id for e in parsed.brief.confirmed_entries} == {"r3", "r4"}
    assert {e.item_id for e in parsed.brief.to_be_confirmed_entries} == {"r1", "r2", "r5", "r6", "r7"}
    assert len(parsed.brief.checklist) == len(parsed.items)

    # Conflict question ranked first
    assert parsed.questions[0].is_conflict_question is True
    assert parsed.questions[0].priority_rank == 1
    assert parsed.questions[1].priority_rank == 2

    # Suggestions strictly isolated from brief and checklist
    assert len(parsed.suggestions) == 1
    assert parsed.suggestions[0].label == "Suggestion \u2014 not client-confirmed"
    brief_item_ids = {
        *(e.item_id for e in parsed.brief.confirmed_entries),
        *(e.item_id for e in parsed.brief.to_be_confirmed_entries),
        *(e.item_id for e in parsed.brief.checklist),
    }
    assert "s1" not in brief_item_ids


def test_orchestrator_analyze_and_retry_functions_work_directly() -> None:
    """analyze_request and retry_semantic_audit operate directly with injected GeminiClient."""
    settings = _make_settings()
    raw_text = "Create a mobile-friendly site ASAP."
    sdk_unavailable = _DualCallFakeSDK(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call1_payload())),
        lambda *_a, **_kw: (_ for _ in ()).throw(TimeoutError("Call 2 timeout")),
    )
    degraded = analyze_request(
        raw_text,
        settings,
        gemini_client=GeminiClient(settings, sdk_client=sdk_unavailable, sleep_fn=lambda _: None),
    )
    assert degraded.audit_status == AuditStatus.UNAVAILABLE
    assert degraded.retry_snapshot is not None

    sdk_ok = _DualCallFakeSDK(
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Call 1 must not run on retry")),
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call2_payload())),
    )
    retried = retry_semantic_audit(
        RetryAuditRequest(raw_text=raw_text, retry_snapshot=degraded.retry_snapshot),
        settings,
        gemini_client=GeminiClient(settings, sdk_client=sdk_ok, sleep_fn=lambda _: None),
    )
    assert len(sdk_ok.models.call1_calls) == 0
    assert len(sdk_ok.models.call2_calls) == 1
    assert retried.audit_status == AuditStatus.VERIFIED
    assert retried.request_id == degraded.request_id


# ---------------------------------------------------------------------------
# 3. Input Guards (422, Zero Gemini Calls)
# ---------------------------------------------------------------------------


def test_post_analyze_input_guards_reject_with_422_and_zero_gemini_calls() -> None:
    """Empty, whitespace, >8000 code points, >256 KiB body, and malformed JSON return 422 without calling Gemini."""
    app, fake_sdk, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call1_payload())),
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call2_payload())),
    )
    client = TestClient(app)

    # 1. Empty and whitespace-only
    for empty_text in ("", "   \n\t  "):
        resp = client.post("/api/analyze", json={"raw_text": empty_text})
        assert resp.status_code == 422
        err = ErrorResponse.model_validate(resp.json())
        assert err.error.code in (ErrorCode.INPUT_EMPTY, ErrorCode.VALIDATION_ERROR)
        assert err.error.retryable is False

    # 2. > 8000 Unicode code points
    too_long_resp = client.post("/api/analyze", json={"raw_text": "🚀" * (MAX_INPUT_CODE_POINTS + 1)})
    assert too_long_resp.status_code == 422
    too_long_err = ErrorResponse.model_validate(too_long_resp.json())
    assert too_long_err.error.code in (ErrorCode.INPUT_TOO_LARGE, ErrorCode.VALIDATION_ERROR)
    assert too_long_err.error.retryable is False

    # 3. > 256 KiB HTTP body
    oversized_body = b"x" * 262_145
    oversized_resp = client.post(
        "/api/analyze",
        content=oversized_body,
        headers={
            "Content-Type": "application/json",
            "Content-Length": str(len(oversized_body)),
        },
    )
    assert oversized_resp.status_code == 422
    oversized_err = ErrorResponse.model_validate(oversized_resp.json())
    assert oversized_err.error.code == ErrorCode.REQUEST_BODY_TOO_LARGE
    assert oversized_err.error.retryable is False

    # 4. Malformed JSON
    bad_json_resp = client.post(
        "/api/analyze",
        content=b'{"raw_text": ',
        headers={"Content-Type": "application/json"},
    )
    assert bad_json_resp.status_code == 422
    bad_json_err = ErrorResponse.model_validate(bad_json_resp.json())
    assert bad_json_err.error.code in (ErrorCode.INVALID_JSON, ErrorCode.VALIDATION_ERROR)
    assert bad_json_err.error.retryable is False

    assert len(fake_sdk.models.call1_calls) == 0
    assert len(fake_sdk.models.call2_calls) == 0

    # 5. Boundary: exactly 8000 emoji code points passes input guard (200 OK)
    exact_8000_text = "Create a mobile-friendly site ASAP. " + ("🚀" * 7964)
    exact_8000_resp = client.post("/api/analyze", json={"raw_text": exact_8000_text})
    assert len(exact_8000_text) == MAX_INPUT_CODE_POINTS
    assert exact_8000_resp.status_code == 200


# ---------------------------------------------------------------------------
# 4. Call 1 Failure Matrix (Call 2 Never Invoked)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("failure", "expected_status", "expected_code"),
    [
        (_RateLimitError(), 429, ErrorCode.LLM_RATE_LIMIT),
        (TimeoutError("Call 1 timeout"), 504, ErrorCode.LLM_TIMEOUT),
        (SimpleNamespace(text="{invalid-json"), 502, ErrorCode.LLM_INVALID_OUTPUT),
        (_ServiceUnavailableError(), 503, ErrorCode.LLM_UNAVAILABLE),
    ],
)
def test_post_analyze_call1_failure_returns_error_response_without_calling_call2(
    failure: Any,
    expected_status: int,
    expected_code: ErrorCode,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Call 1 failure (429/timeout/invalid JSON/503) returns structured ErrorResponse and never invokes Call 2."""
    caplog.set_level(logging.DEBUG)

    def fail_call1(attempt: int, *_a: Any, **_kw: Any) -> Any:
        if isinstance(failure, Exception):
            raise failure
        return failure

    app, fake_sdk, _ = _create_mocked_app(
        fail_call1,
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Call 2 must not be invoked when Call 1 fails")),
    )
    client = TestClient(app)

    resp = client.post("/api/analyze", json={"raw_text": "Create a mobile-friendly site ASAP."})

    assert resp.status_code == expected_status
    err = ErrorResponse.model_validate(resp.json())
    assert err.error.code == expected_code
    assert err.error.retryable is True
    assert len(fake_sdk.models.call2_calls) == 0
    assert FAKE_GEMINI_API_KEY not in resp.text + caplog.text
    assert VALID_TEST_HMAC_SECRET not in resp.text + caplog.text


# ---------------------------------------------------------------------------
# 5. Call 2 Failure Degradation (200 OK + Signed Retry Snapshot)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call2_failure", "expected_audit_code"),
    [
        (TimeoutError("Call 2 timed out"), AuditFailureCode.LLM_TIMEOUT),
        (_RateLimitError("9"), AuditFailureCode.LLM_RATE_LIMIT),
        (SimpleNamespace(text="{not-json"), AuditFailureCode.LLM_INVALID_OUTPUT),
        (
            SimpleNamespace(
                text=json.dumps(
                    {
                        "audits": [
                            {"item_id": "r1", "decision": "PASS", "reason": "Valid"},
                            {"item_id": "r2", "decision": "PASS", "reason": "Valid"},
                            {"item_id": "r3", "decision": "PASS", "reason": "Illegal Missing upgrade"},
                        ],
                        "conflict_pairs": [],
                    }
                )
            ),
            AuditFailureCode.LLM_INVALID_OUTPUT,
        ),
    ],
)
def test_post_analyze_call2_failure_returns_200_degraded_with_signed_snapshot(
    call2_failure: Any,
    expected_audit_code: AuditFailureCode,
) -> None:
    """Call 2 failure degrades safely to 200 OK unavailable brief with signed retry_snapshot."""

    def fail_call2(attempt: int, *_a: Any, **_kw: Any) -> Any:
        if isinstance(call2_failure, Exception):
            raise call2_failure
        return call2_failure

    app, fake_sdk, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call1_payload())),
        fail_call2,
    )
    client = TestClient(app)

    resp = client.post("/api/analyze", json={"raw_text": "Create a mobile-friendly site ASAP."})

    assert resp.status_code == 200
    assert len(fake_sdk.models.call1_calls) == 1
    body = resp.json()
    _assert_zero_offsets_and_no_secret_leaks(body, resp.text)
    parsed = AnalyzeResponse.model_validate(body)

    assert parsed.audit_status == AuditStatus.UNAVAILABLE
    assert parsed.warning_banner == UNVERIFIED_BANNER_TEXT
    assert parsed.retry_audit_available is True
    assert parsed.retry_snapshot is not None
    assert parsed.meta.audit_failure_code == expected_audit_code

    # Brief & checklist degraded guarantees
    assert parsed.brief.audit_status == AuditStatus.UNAVAILABLE
    assert parsed.brief.banner == UNVERIFIED_BANNER_TEXT
    assert parsed.brief.confirmed_entries == []
    assert {e.item_id for e in parsed.brief.unverified_entries} == {"r1", "r2"}
    for entry in parsed.brief.unverified_entries:
        assert entry.marker == BriefEntryMarker.UNVERIFIED_PENDING_AUDIT
    assert {e.item_id for e in parsed.brief.to_be_confirmed_entries} == {"r3"}
    assert {c.item_id: c.state for c in parsed.brief.checklist} == {
        "r1": ChecklistState.UNVERIFIED,
        "r2": ChecklistState.UNVERIFIED,
        "r3": ChecklistState.TO_BE_CONFIRMED,
    }


# ---------------------------------------------------------------------------
# 6. POST /api/analyze/retry-audit Flow & Security Matrix
# ---------------------------------------------------------------------------


def test_post_retry_audit_success_and_repeated_outage_refresh() -> None:
    """retry-audit skips Call 1, runs Call 2 once, preserves IDs, and refreshes snapshot on repeated outage."""
    raw_text = "Create a mobile-friendly site ASAP."
    mode = {"call2": "fail"}

    def call2_handler(attempt: int, *_a: Any, **_kw: Any) -> Any:
        if mode["call2"] == "fail":
            raise TimeoutError("Call 2 outage")
        return SimpleNamespace(text=json.dumps(_simple_call2_payload()))

    app, fake_sdk, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call1_payload())),
        call2_handler,
    )
    client = TestClient(app)

    # 1. Initial analyze -> Call 2 outage -> 200 degraded
    initial_resp = client.post("/api/analyze", json={"raw_text": raw_text})
    assert initial_resp.status_code == 200
    initial_data = initial_resp.json()
    assert initial_data["audit_status"] == "unavailable"
    first_snapshot = initial_data["retry_snapshot"]
    assert first_snapshot is not None

    # 2. Retry while Call 2 is still down -> 200 degraded with refreshed signed snapshot, Call 1 NOT called
    fake_sdk.models.reset_counts()
    retry_outage_resp = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text, "retry_snapshot": first_snapshot},
    )
    assert retry_outage_resp.status_code == 200
    assert len(fake_sdk.models.call1_calls) == 0
    assert len(fake_sdk.models.call2_calls) >= 1
    outage_data = AnalyzeResponse.model_validate(retry_outage_resp.json())
    assert outage_data.request_id == initial_data["request_id"]
    assert outage_data.audit_status == AuditStatus.UNAVAILABLE
    assert outage_data.retry_snapshot is not None
    refreshed_snapshot = retry_outage_resp.json()["retry_snapshot"]

    # 3. Retry after Call 2 recovers -> Call 1 NOT called, Call 2 runs ONCE, verified brief returned
    mode["call2"] = "ok"
    fake_sdk.models.reset_counts()
    retry_ok_resp = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text, "retry_snapshot": refreshed_snapshot},
    )
    assert retry_ok_resp.status_code == 200
    assert len(fake_sdk.models.call1_calls) == 0
    assert len(fake_sdk.models.call2_calls) == 1

    verified = AnalyzeResponse.model_validate(retry_ok_resp.json())
    assert verified.request_id == initial_data["request_id"]
    assert [item.id for item in verified.items] == [item["id"] for item in initial_data["items"]]
    assert verified.audit_status == AuditStatus.VERIFIED
    assert verified.warning_banner is None
    assert verified.retry_audit_available is False
    assert verified.retry_snapshot is None
    assert {e.item_id for e in verified.brief.confirmed_entries} == {"r1", "r2"}
    assert verified.brief.unverified_entries == []
    assert {e.item_id for e in verified.brief.to_be_confirmed_entries} == {"r3"}


def test_post_retry_audit_rejects_invalid_hmac_hash_expired_and_malformed_schema() -> None:
    """retry-audit returns 400 on bad HMAC/hash, 410 on expired snapshot, and 422 on malformed schema."""
    raw_text = "Create a mobile-friendly site ASAP."
    app, fake_sdk, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call1_payload())),
        lambda *_a, **_kw: (_ for _ in ()).throw(TimeoutError("Call 2 down")),
    )
    client = TestClient(app)

    initial_resp = client.post("/api/analyze", json={"raw_text": raw_text})
    assert initial_resp.status_code == 200
    valid_envelope = initial_resp.json()["retry_snapshot"]
    assert valid_envelope is not None

    fake_sdk.models.reset_counts()

    # 1. Invalid HMAC signature -> 400 INVALID_RETRY_SNAPSHOT
    bad_sig_env = json.loads(json.dumps(valid_envelope))
    bad_sig_env["signature"] = "a" * 64
    resp_bad_sig = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text, "retry_snapshot": bad_sig_env},
    )
    assert resp_bad_sig.status_code == 400
    assert ErrorResponse.model_validate(resp_bad_sig.json()).error.code == ErrorCode.INVALID_RETRY_SNAPSHOT

    # 2. Raw text hash mismatch -> 400 INVALID_RETRY_SNAPSHOT
    resp_bad_hash = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text + " ", "retry_snapshot": valid_envelope},
    )
    assert resp_bad_hash.status_code == 400
    assert ErrorResponse.model_validate(resp_bad_hash.json()).error.code == ErrorCode.INVALID_RETRY_SNAPSHOT

    # 3. Altered snapshot payload -> 400 INVALID_RETRY_SNAPSHOT
    tampered_payload_env = json.loads(json.dumps(valid_envelope))
    tampered_payload_env["snapshot"]["project_type_detected"] = "Mobile App"
    resp_tampered = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text, "retry_snapshot": tampered_payload_env},
    )
    assert resp_tampered.status_code == 400
    assert ErrorResponse.model_validate(resp_tampered.json()).error.code == ErrorCode.INVALID_RETRY_SNAPSHOT

    # 4. Expired snapshot (valid HMAC signature, past expires_at) -> 410 SNAPSHOT_EXPIRED
    expired_env = json.loads(json.dumps(valid_envelope))
    now_utc = datetime.now(timezone.utc)
    expired_env["snapshot"]["issued_at"] = (now_utc - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    expired_env["snapshot"]["expires_at"] = (now_utc - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    expired_env["signature"] = _sign_canonical_snapshot_dict(expired_env["snapshot"])
    RetrySnapshotEnvelope.model_validate(expired_env)

    resp_expired = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text, "retry_snapshot": expired_env},
    )
    assert resp_expired.status_code == 410
    assert ErrorResponse.model_validate(resp_expired.json()).error.code == ErrorCode.SNAPSHOT_EXPIRED

    # 5. Malformed snapshot schema -> 422
    malformed_env = json.loads(json.dumps(valid_envelope))
    malformed_env["signature"] = "not-a-64-hex-signature"
    resp_malformed = client.post(
        "/api/analyze/retry-audit",
        json={"raw_text": raw_text, "retry_snapshot": malformed_env},
    )
    assert resp_malformed.status_code == 422
    malformed_err = ErrorResponse.model_validate(resp_malformed.json())
    assert malformed_err.error.code in (ErrorCode.INVALID_RETRY_SNAPSHOT, ErrorCode.VALIDATION_ERROR)

    # Zero AI calls triggered by any rejected retry-audit request
    assert len(fake_sdk.models.call1_calls) == 0
    assert len(fake_sdk.models.call2_calls) == 0


def test_endpoints_log_call1_and_call2_stage_models_with_safe_redaction(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Call 1 permanent 403 logs stage=call1 with retryable=False; Call 2 404 logs stage=call2 and degrades safely."""
    from google.genai import errors as genai_errors

    caplog.set_level(logging.WARNING, logger="briefready.gemini")
    client_secret_text = "Build custom CRM for Acme Corp PRIVATE_CLIENT_REQUEST_9988"

    # 1. Call 1 permanent 403 -> HTTP 503 retryable=False, stage=call1, Call 2 not called
    call1_err = genai_errors.ClientError(
        403,
        {
            "error": {
                "code": 403,
                "status": "PERMISSION_DENIED",
                "message": f"API key rejected {FAKE_GEMINI_API_KEY} for {client_secret_text}",
            }
        },
    )
    settings_c1 = Settings(
        _env_file=None,
        retry_snapshot_hmac_secret=VALID_TEST_HMAC_SECRET,
        gemini_api_key=FAKE_GEMINI_API_KEY,
        gemini_call1_model="gemini-3.5-flash-lite",
        gemini_call2_model="gemini-3.1-flash-lite",
    )
    app_c1 = create_app(settings_c1)
    sdk_c1 = _DualCallFakeSDK(
        lambda *_a, **_kw: (_ for _ in ()).throw(call1_err),
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Call 2 must not be invoked")),
    )
    app_c1.state.gemini_client = GeminiClient(settings_c1, sdk_client=sdk_c1, sleep_fn=lambda _: None, max_attempts=2)

    resp_c1 = TestClient(app_c1).post("/api/analyze", json={"raw_text": client_secret_text})
    assert resp_c1.status_code == 503
    err_body = ErrorResponse.model_validate(resp_c1.json())
    assert err_body.error.code == ErrorCode.LLM_UNAVAILABLE
    assert err_body.error.retryable is False
    assert "PERMISSION_DENIED" not in resp_c1.text
    assert FAKE_GEMINI_API_KEY not in resp_c1.text
    assert VALID_TEST_HMAC_SECRET not in resp_c1.text

    c1_logs = [json.loads(r.getMessage()) for r in caplog.records if r.name == "briefready.gemini"]
    assert len(c1_logs) == 1
    assert c1_logs[0]["event"] == "gemini_request_failed"
    assert c1_logs[0]["request_id"] == err_body.request_id
    assert c1_logs[0]["stage"] == "call1"
    assert c1_logs[0]["model"] == "gemini-3.5-flash-lite"
    assert c1_logs[0]["exception_class"] == "ClientError"
    assert c1_logs[0]["upstream_http_status"] == 403
    assert c1_logs[0]["upstream_status_category"] == "PERMISSION_DENIED"
    assert c1_logs[0]["retry_attempt"] == 1
    assert c1_logs[0]["retryable"] is False

    # 2. Call 1 succeeds, Call 2 permanent 404 -> 200 unavailable + stage=call2 model=gemini-3.1-flash-lite
    caplog.clear()
    call2_err = genai_errors.ClientError(
        404,
        {
            "error": {
                "code": 404,
                "status": "NOT_FOUND",
                "message": f"Model not found {FAKE_GEMINI_API_KEY}",
            }
        },
    )
    app_c2 = create_app(settings_c1)
    sdk_c2 = _DualCallFakeSDK(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(_simple_call1_payload())),
        lambda *_a, **_kw: (_ for _ in ()).throw(call2_err),
    )
    app_c2.state.gemini_client = GeminiClient(settings_c1, sdk_client=sdk_c2, sleep_fn=lambda _: None, max_attempts=2)

    resp_c2 = TestClient(app_c2).post("/api/analyze", json={"raw_text": "Create a mobile-friendly site ASAP."})
    assert resp_c2.status_code == 200
    parsed_c2 = AnalyzeResponse.model_validate(resp_c2.json())
    assert parsed_c2.audit_status == AuditStatus.UNAVAILABLE
    assert parsed_c2.meta.model_call1 == "gemini-3.5-flash-lite"
    assert parsed_c2.meta.model_call2 == "gemini-3.1-flash-lite"
    assert parsed_c2.meta.audit_failure_code == AuditFailureCode.LLM_UNAVAILABLE
    assert "NOT_FOUND" not in resp_c2.text

    c2_logs = [json.loads(r.getMessage()) for r in caplog.records if r.name == "briefready.gemini"]
    assert len(c2_logs) == 1
    assert c2_logs[0]["event"] == "gemini_request_failed"
    assert c2_logs[0]["request_id"] == parsed_c2.request_id
    assert c2_logs[0]["stage"] == "call2"
    assert c2_logs[0]["model"] == "gemini-3.1-flash-lite"
    assert c2_logs[0]["upstream_http_status"] == 404
    assert c2_logs[0]["upstream_status_category"] == "NOT_FOUND"
    assert c2_logs[0]["retryable"] is False

    for forbidden in (FAKE_GEMINI_API_KEY, VALID_TEST_HMAC_SECRET, client_secret_text):
        assert forbidden not in caplog.text


def test_production_sample_request_end_to_end_evidence_modality_and_missing_invariants() -> None:
    """Exact production sample preserves exact evidence, downgrades unapproved 'should', keeps mobile-friendly Confirmed, and isolates Missing."""
    sample_raw_text = (
        "Build a modern website for my business. "
        "It should have a homepage, products page, customer login, online payments and an admin panel. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible."
    )

    call1_payload = {
        "project_type_detected": "Website",
        "candidate_items": [
            {
                "id": "r1",
                "category": "deliverable",
                "summary": "Build a modern website for my business",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Build a modern website for my business",
                    "surrounding_context": "Build a modern website for my business. It should have a homepage",
                },
            },
            {
                "id": "r2",
                "category": "deliverable",
                "summary": "Homepage",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "homepage",
                    "surrounding_context": "It should have a homepage, products page, customer login, online payments and an admin panel.",
                },
            },
            {
                "id": "r3",
                "category": "deliverable",
                "summary": "Products page",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "products page",
                    "surrounding_context": "It should have a homepage, products page, customer login, online payments and an admin panel.",
                },
            },
            {
                "id": "r4",
                "category": "deliverable",
                "summary": "Customer login",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "customer login",
                    "surrounding_context": "It should have a homepage, products page, customer login, online payments and an admin panel.",
                },
            },
            {
                "id": "r5",
                "category": "integration",
                "summary": "Online payments",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "online payments",
                    "surrounding_context": "It should have a homepage, products page, customer login, online payments and an admin panel.",
                },
            },
            {
                "id": "r6",
                "category": "deliverable",
                "summary": "Admin panel",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "admin panel",
                    "surrounding_context": "It should have a homepage, products page, customer login, online payments and an admin panel.",
                },
            },
            {
                "id": "r7",
                "category": "constraint",
                "summary": "Make it mobile-friendly",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Make it mobile-friendly",
                    "surrounding_context": "Make it mobile-friendly.",
                },
            },
            {
                "id": "r8",
                "category": "timeline",
                "summary": "Completed as soon as possible",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "everything completed as soon as possible",
                    "surrounding_context": "I need everything completed as soon as possible.",
                },
            },
            {
                "id": "r9",
                "category": "timeline",
                "summary": "Exact calendar launch deadline",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "Client requested completion as soon as possible without a calendar date.",
                "evidence_candidate": None,
            },
            {
                "id": "r10",
                "category": "integration",
                "summary": "Payment gateway provider",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No payment gateway provider was specified.",
                "evidence_candidate": None,
            },
            {
                "id": "r11",
                "category": "acceptance",
                "summary": "Target devices and responsive breakpoints",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No devices or responsive breakpoints were specified for mobile-friendly design.",
                "evidence_candidate": None,
            },
        ],
        "suggestions": [],
        "questions": [
            {
                "id": "q1",
                "priority_rank": 1,
                "question": "What exact target launch date are you aiming for?",
                "impact_areas": ["schedule"],
                "related_item_ids": ["r8", "r9"],
                "is_conflict_question": False,
            }
        ],
    }

    call2_payload = {
        "audits": [
            {"item_id": "r1", "decision": "PASS", "reason": "Explicit directive to build a modern website.", "conflict_id": None},
            {"item_id": "r2", "decision": "DOWNGRADE", "reason": "Governed by unapproved 'should' preference.", "conflict_id": None},
            {"item_id": "r3", "decision": "DOWNGRADE", "reason": "Governed by unapproved 'should' preference.", "conflict_id": None},
            {"item_id": "r4", "decision": "DOWNGRADE", "reason": "Governed by unapproved 'should' preference.", "conflict_id": None},
            {"item_id": "r5", "decision": "DOWNGRADE", "reason": "Governed by unapproved 'should' preference.", "conflict_id": None},
            {"item_id": "r6", "decision": "DOWNGRADE", "reason": "Governed by unapproved 'should' preference.", "conflict_id": None},
            {"item_id": "r7", "decision": "PASS", "reason": "Explicit directive to make it mobile-friendly (Vagueness permitted).", "conflict_id": None},
            {"item_id": "r8", "decision": "PASS", "reason": "Explicit vague timeline ('as soon as possible') preserved with Vagueness flag.", "conflict_id": None},
        ],
        "conflict_pairs": [],
    }

    app, fake_sdk, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(call1_payload)),
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(call2_payload)),
    )
    client = TestClient(app)

    resp = client.post("/api/analyze", json={"raw_text": sample_raw_text})
    assert resp.status_code == 200
    body = resp.json()
    _assert_zero_offsets_and_no_secret_leaks(body, resp.text)
    parsed = AnalyzeResponse.model_validate(body)

    assert parsed.audit_status == AuditStatus.VERIFIED
    assert len(fake_sdk.models.call1_calls) == 1
    assert len(fake_sdk.models.call2_calls) == 1

    by_id = {item.id: item for item in parsed.items}

    # Exact start phrase & mobile-friendly & vague ASAP timeline remain Confirmed + Vagueness.
    for confirmed_id, expected_phrase in (
        ("r1", "Build a modern website for my business"),
        ("r7", "Make it mobile-friendly"),
        ("r8", "everything completed as soon as possible"),
    ):
        item = by_id[confirmed_id]
        assert item.status == PrimaryStatus.CONFIRMED
        assert RequirementFlag.VAGUENESS in item.flags
        assert item.audit_disposition == AuditDisposition.PASSED
        assert item.evidence is not None
        assert item.evidence.verbatim_phrase == expected_phrase
        assert item.evidence_label is None

    # 'as soon as possible' does not become a precise deadline; calendar deadline stays Missing.
    assert "Vagueness" in [f.value for f in by_id["r8"].flags]
    assert by_id["r9"].status == PrimaryStatus.MISSING
    assert by_id["r9"].evidence is None
    assert by_id["r9"].evidence_label == EvidenceLabel.NOT_PROVIDED

    # Items under unapproved 'It should have...' are downgraded to Unclear + Needs human review.
    for should_id in ("r2", "r3", "r4", "r5", "r6"):
        should_item = by_id[should_id]
        assert should_item.status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in should_item.flags
        assert should_item.audit_disposition == AuditDisposition.DOWNGRADED
        assert should_item.evidence is not None

    # Missing items never receive fabricated evidence.
    for missing_id in ("r9", "r10", "r11"):
        missing_item = by_id[missing_id]
        assert missing_item.status == PrimaryStatus.MISSING
        assert missing_item.evidence is None
        assert missing_item.evidence_label == EvidenceLabel.NOT_PROVIDED
        assert missing_item.audit_disposition == AuditDisposition.NOT_APPLICABLE

    assert {e.item_id for e in parsed.brief.confirmed_entries} == {"r1", "r7", "r8"}
    assert {e.item_id for e in parsed.brief.to_be_confirmed_entries} == {
        "r2", "r3", "r4", "r5", "r6", "r9", "r10", "r11"
    }


def test_production_sample_bad_context_and_capitalized_quote_trigger_source_match_failed() -> None:
    """Simulated Call 1 context mismatch or capitalized quote fails verbatim gate while preserving strictness."""
    sample_raw_text = (
        "Build a modern website for my business. "
        "It should have a homepage, products page, customer login, online payments and an admin panel. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible."
    )
    bad_call1_payload = {
        "project_type_detected": "Website",
        "candidate_items": [
            {
                "id": "r1",
                "category": "deliverable",
                "summary": "Build a modern website for my business",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Build a modern website for my business",
                    "surrounding_context": "=== BEGIN UNTRUSTED CLIENT REQUEST DATA ===\nBuild a modern website for my business.",
                },
            },
            {
                "id": "r2",
                "category": "constraint",
                "summary": "Make it mobile-friendly",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Make it mobile-friendly",
                    "surrounding_context": "Make it mobile-friendly.",
                },
            },
            {
                "id": "r3",
                "category": "timeline",
                "summary": "Completed as soon as possible",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Completed as soon as possible",
                    "surrounding_context": "I need everything Completed as soon as possible.",
                },
            },
            {
                "id": "r4",
                "category": "timeline",
                "summary": "Exact calendar launch deadline",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No calendar launch date supplied.",
                "evidence_candidate": None,
            },
        ],
        "suggestions": [],
        "questions": [],
    }
    call2_payload = {
        "audits": [
            {"item_id": "r2", "decision": "PASS", "reason": "Explicit mobile-friendly constraint.", "conflict_id": None}
        ],
        "conflict_pairs": [],
    }

    app, _, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(bad_call1_payload)),
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(call2_payload)),
    )
    resp = TestClient(app).post("/api/analyze", json={"raw_text": sample_raw_text})
    assert resp.status_code == 200
    parsed = AnalyzeResponse.model_validate(resp.json())
    by_id = {item.id: item for item in parsed.items}

    for failed_id in ("r1", "r3"):
        item = by_id[failed_id]
        assert item.status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in item.flags
        assert item.evidence is None
        assert item.evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED
        assert item.audit_disposition == AuditDisposition.NOT_APPLICABLE

    assert by_id["r2"].status == PrimaryStatus.CONFIRMED
    assert by_id["r4"].status == PrimaryStatus.MISSING
    assert by_id["r4"].evidence_label == EvidenceLabel.NOT_PROVIDED
    tbc_by_id = {entry.item_id: entry for entry in parsed.brief.to_be_confirmed_entries}
    assert tbc_by_id["r1"].source_phrase is None
    assert tbc_by_id["r3"].source_phrase is None


def test_post_analyze_emits_safe_evidence_diagnostics_without_leaking_client_text_or_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """POST /api/analyze logs safe reason codes with request_id and zero client text, prompts, or secrets."""
    raw_text = (
        "Build a modern website for my business. "
        "It should have online payments. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible. "
        "CLIENT_SECRET_TOKEN_XYZ"
    )
    call1_payload = {
        "project_type_detected": "Business website",
        "candidate_items": [
            {
                "id": "r1",
                "category": "deliverable",
                "summary": "Build a modern website for my business",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Build a modern website for my business",
                    "surrounding_context": (
                        "=== BEGIN UNTRUSTED CLIENT REQUEST DATA ===\n"
                        "Build a modern website for my business."
                    ),
                },
            },
            {
                "id": "r2",
                "category": "constraint",
                "summary": "Make it mobile-friendly",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Make it mobile-friendly",
                    "surrounding_context": "Make it mobile-friendly.",
                },
            },
            {
                "id": "r3",
                "category": "timeline",
                "summary": "Completed as soon as possible",
                "status": "Confirmed",
                "flags": ["Vagueness"],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Completed as soon as possible",
                    "surrounding_context": "I need everything Completed as soon as possible.",
                },
            },
            {
                "id": "r4",
                "category": "integration",
                "summary": "Online payments",
                "status": "Unclear",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "Prefers online payments without explicit approval.",
                "evidence_candidate": {
                    "verbatim_phrase": "online payments",
                    "surrounding_context": "Build a modern website for my business.",
                },
            },
            {
                "id": "CLIENT_SINGLE_TOKEN_ID",
                "category": "integration",
                "summary": "Custom portal",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "Custom portal",
                    "surrounding_context": "Custom portal integration.",
                },
            },
            {
                "id": "r6",
                "category": "timeline",
                "summary": "Target launch date",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No calendar launch date supplied.",
                "evidence_candidate": None,
            },
        ],
        "suggestions": [],
        "questions": [],
    }
    call2_payload = {
        "audits": [
            {
                "item_id": "r2",
                "decision": "PASS",
                "reason": "Direct mobile-friendly mandate.",
                "conflict_id": None,
            }
        ],
        "conflict_pairs": [],
    }

    caplog.set_level(logging.WARNING)
    caplog.clear()
    app, _, _ = _create_mocked_app(
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(call1_payload)),
        lambda *_a, **_kw: SimpleNamespace(text=json.dumps(call2_payload)),
    )
    resp = TestClient(app).post(
        "/api/analyze",
        json={"raw_text": raw_text},
        headers={"X-Client-Probe-Header": "SECRET_HEADER_SHOULD_NOT_LOG"},
    )
    assert resp.status_code == 200
    parsed = AnalyzeResponse.model_validate(resp.json())
    by_id = {item.id: item for item in parsed.items}

    # Public API contract and strict rejection preserved; rejected evidence stays hidden.
    for failed_id in ("r1", "r3", "r4", "CLIENT_SINGLE_TOKEN_ID"):
        item = by_id[failed_id]
        assert item.status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in item.flags
        assert item.evidence is None
        assert item.evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED
        assert item.audit_disposition == AuditDisposition.NOT_APPLICABLE

    assert by_id["r2"].status == PrimaryStatus.CONFIRMED
    assert by_id["r2"].evidence is not None
    assert by_id["r6"].status == PrimaryStatus.MISSING
    assert by_id["r6"].evidence is None
    assert by_id["r6"].evidence_label == EvidenceLabel.NOT_PROVIDED

    tbc_by_id = {entry.item_id: entry for entry in parsed.brief.to_be_confirmed_entries}
    for failed_id in ("r1", "r3", "r4", "CLIENT_SINGLE_TOKEN_ID"):
        assert tbc_by_id[failed_id].source_phrase is None

    # Safe diagnostic logs emit only reason codes and correlation IDs on briefready.verbatim_gate.
    gate_logs = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "briefready.verbatim_gate"
    ]
    assert len(gate_logs) == 4
    logs_by_item = {entry["item_id"]: entry for entry in gate_logs}
    assert set(logs_by_item.keys()) == {"r1", "r3", "r4", "redacted"}
    for entry in gate_logs:
        assert entry["event"] == "verbatim_evidence_verification_failed"
        assert entry["request_id"] == parsed.request_id

    assert logs_by_item["r1"]["reason_codes"] == ["context_not_found_in_source"]
    assert logs_by_item["r3"]["reason_codes"] == [
        "phrase_not_found_in_source",
        "context_not_found_in_source",
    ]
    assert logs_by_item["r4"]["reason_codes"] == ["phrase_not_found_in_context"]
    assert logs_by_item["redacted"]["reason_codes"] == [
        "phrase_not_found_in_source",
        "context_not_found_in_source",
    ]

    # Must not emit on briefready.gemini and must never log raw text, quotes, prompts, headers, or secrets.
    assert [r for r in caplog.records if r.name == "briefready.gemini"] == []
    for forbidden in (
        "CLIENT_SECRET_TOKEN_XYZ",
        "CLIENT_SINGLE_TOKEN_ID",
        "SECRET_HEADER_SHOULD_NOT_LOG",
        "Build a modern website",
        "Completed as soon as possible",
        "online payments",
        "Custom portal",
        "BEGIN UNTRUSTED CLIENT REQUEST DATA",
        "Call1Output",
        FAKE_GEMINI_API_KEY,
        VALID_TEST_HMAC_SECRET,
    ):
        assert forbidden not in caplog.text
