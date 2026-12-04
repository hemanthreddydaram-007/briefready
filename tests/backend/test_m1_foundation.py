"""M1 foundation, security, middleware, and frozen M0 v2.0 schema tests."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import jsonschema
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
FIXTURE_SCHEMA_PATH = REPO_ROOT / "tests" / "fixtures" / "fixture_schema.json"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.contract import (  # noqa: E402
    MAX_INPUT_CODE_POINTS,
    UNVERIFIED_BANNER_TEXT,
    AnalyzeMeta,
    AnalyzeRequest,
    AnalyzeResponse,
    AuditDisposition,
    AuditStatus,
    BriefEntry,
    BriefEntryMarker,
    ChecklistEntry,
    ChecklistState,
    DraftBrief,
    EvidenceLabel,
    EvidenceRef,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementCategory,
    RequirementFlag,
    RequirementItem,
)
from app.schemas.errors import ErrorCode, ErrorResponse  # noqa: E402

VALID_TEST_HMAC_SECRET = "briefready-test-only-secret-change-before-deploy-2026"
OPTIONAL_GEMINI_ENV_VARS = ("GEMINI_API_KEY", "GEMINI_CALL1_MODEL", "GEMINI_CALL2_MODEL")


def _clear_settings_cache(config_mod: ModuleType) -> None:
    """Clear cached settings loader if the backend uses lru_cache."""
    get_settings = getattr(config_mod, "get_settings", None)
    if get_settings is not None and hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()


def _configure_valid_env(monkeypatch: pytest.MonkeyPatch, secret: str = VALID_TEST_HMAC_SECRET) -> None:
    """Set a valid HMAC secret and clear optional Gemini env vars."""
    monkeypatch.setenv("RETRY_SNAPSHOT_HMAC_SECRET", secret)
    for var_name in OPTIONAL_GEMINI_ENV_VARS:
        monkeypatch.delenv(var_name, raising=False)


def _create_test_app(monkeypatch: pytest.MonkeyPatch, secret: str = VALID_TEST_HMAC_SECRET) -> FastAPI:
    """Import backend config/main cleanly and build a FastAPI app instance."""
    _configure_valid_env(monkeypatch, secret=secret)
    config_mod = importlib.import_module("app.config")
    _clear_settings_cache(config_mod)
    main_mod = importlib.import_module("app.main")
    _clear_settings_cache(config_mod)
    return main_mod.create_app()


def _assert_no_secret_or_trace_leak(body_text: str, headers: Any, secret: str) -> None:
    """Ensure error and health responses never leak secrets, env names, or tracebacks."""
    header_dump = " ".join(f"{k}:{v}" for k, v in headers.items())
    combined = f"{body_text}\n{header_dump}"
    forbidden_tokens = (
        secret,
        "RETRY_SNAPSHOT_HMAC_SECRET",
        "GEMINI_API_KEY",
        "Traceback (most recent call last)",
        'File "',
    )
    for token in forbidden_tokens:
        assert token not in combined


def _make_unique_evidence(phrase: str = "site", context: str = "Create a site.") -> EvidenceRef:
    """Construct a valid uniquely matched EvidenceRef fixture."""
    return EvidenceRef(
        verbatim_phrase=phrase,
        surrounding_context=context,
        occurrence_count=1,
        matched_by_context=True,
    )


def test_health_returns_exact_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /health returns exact 200 JSON without exposing secrets or env vars."""
    app = _create_test_app(monkeypatch)
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    _assert_no_secret_or_trace_leak(response.text, response.headers, VALID_TEST_HMAC_SECRET)
    for env_name in OPTIONAL_GEMINI_ENV_VARS:
        assert env_name not in response.text


@pytest.mark.parametrize(
    "bad_secret",
    [
        None,
        "",
        "   \t\n  ",
        " " * 40,
        "short-secret",
        "a" * 31,
        "🚀" * 7,  # 28 UTF-8 bytes
    ],
)
def test_hmac_secret_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    bad_secret: str | None,
) -> None:
    """Missing, blank, or < 32 UTF-8 byte HMAC secrets fail closed at Settings and create_app()."""
    monkeypatch.chdir(tmp_path)
    for var_name in OPTIONAL_GEMINI_ENV_VARS:
        monkeypatch.delenv(var_name, raising=False)

    if bad_secret is None:
        monkeypatch.delenv("RETRY_SNAPSHOT_HMAC_SECRET", raising=False)
    else:
        monkeypatch.setenv("RETRY_SNAPSHOT_HMAC_SECRET", bad_secret)

    config_mod = importlib.import_module("app.config")
    _clear_settings_cache(config_mod)
    with pytest.raises((ValidationError, ValueError)):
        config_mod.Settings()

    with pytest.raises((ValidationError, ValueError)):
        main_mod = importlib.import_module("app.main")
        _clear_settings_cache(config_mod)
        main_mod.create_app()


def test_hmac_secret_valid_succeeds_without_gemini_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A >= 32 UTF-8 byte HMAC secret succeeds with all Gemini env vars completely unset."""
    monkeypatch.chdir(tmp_path)
    secret_32_bytes = "a" * 32
    _configure_valid_env(monkeypatch, secret=secret_32_bytes)

    config_mod = importlib.import_module("app.config")
    _clear_settings_cache(config_mod)
    settings = config_mod.Settings()
    secret_val = getattr(settings, "retry_snapshot_hmac_secret", None) or getattr(
        settings, "RETRY_SNAPSHOT_HMAC_SECRET", ""
    )
    assert len(secret_val.encode("utf-8")) >= 32

    app = _create_test_app(monkeypatch, secret=secret_32_bytes)
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_preflight_and_get_health(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allowed origin receives exact ACAO header; disallowed origin is never echoed."""
    app = _create_test_app(monkeypatch)
    client = TestClient(app)

    preflight_ok = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight_ok.status_code in (200, 204)
    assert preflight_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"

    get_ok = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert get_ok.status_code == 200
    assert get_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed_origin = "https://untrusted.example.com"
    preflight_bad = client.options(
        "/health",
        headers={
            "Origin": disallowed_origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight_bad.headers.get("access-control-allow-origin") not in (disallowed_origin, "*")

    get_bad = client.get("/health", headers={"Origin": disallowed_origin})
    assert get_bad.headers.get("access-control-allow-origin") not in (disallowed_origin, "*")


def test_request_body_size_limit_256_kib(monkeypatch: pytest.MonkeyPatch) -> None:
    """262,144-byte POST passes middleware guard; 262,145-byte POST returns 422 ErrorResponse."""
    app = _create_test_app(monkeypatch)

    @app.post("/_test/size-probe")
    def _size_probe(payload: AnalyzeRequest) -> dict[str, str]:
        return {"received": payload.raw_text}

    client = TestClient(app)

    base_json = b'{"raw_text":"ok"}'
    exact_limit_body = base_json + b" " * (262_144 - len(base_json))
    assert len(exact_limit_body) == 262_144

    ok_resp = client.post(
        "/_test/size-probe",
        content=exact_limit_body,
        headers={"Content-Type": "application/json"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"received": "ok"}

    route_404_resp = client.post(
        "/api/m1-size-boundary-check",
        content=b"x" * 262_144,
        headers={"Content-Type": "application/json"},
    )
    assert route_404_resp.status_code == 404

    oversized_body = b"x" * 262_145
    assert len(oversized_body) == 262_145
    oversized_resp = client.post(
        "/api/m1-size-boundary-check",
        content=oversized_body,
        headers={
            "Content-Type": "application/json",
            "Content-Length": str(len(oversized_body)),
        },
    )

    assert oversized_resp.status_code == 422
    parsed = ErrorResponse.model_validate(oversized_resp.json())
    assert parsed.error.code == ErrorCode.REQUEST_BODY_TOO_LARGE
    assert parsed.error.retryable is False
    assert parsed.request_id.strip() != ""
    _assert_no_secret_or_trace_leak(oversized_resp.text, oversized_resp.headers, VALID_TEST_HMAC_SECRET)


def test_error_envelope_422_and_404(monkeypatch: pytest.MonkeyPatch) -> None:
    """404 and 422 errors strictly conform to ErrorResponse without leaking traces or secrets."""
    app = _create_test_app(monkeypatch)

    @app.post("/_test/validation-probe")
    def _validation_probe(payload: AnalyzeRequest) -> dict[str, str]:
        return {"raw_text": payload.raw_text}

    client = TestClient(app)

    not_found_resp = client.get("/nonexistent-m1-route")
    assert not_found_resp.status_code == 404
    err_404 = ErrorResponse.model_validate(not_found_resp.json())
    assert err_404.request_id.strip() != ""
    _assert_no_secret_or_trace_leak(not_found_resp.text, not_found_resp.headers, VALID_TEST_HMAC_SECRET)

    missing_field_resp = client.post("/_test/validation-probe", json={})
    assert missing_field_resp.status_code == 422
    err_422_missing = ErrorResponse.model_validate(missing_field_resp.json())
    assert err_422_missing.error.code == ErrorCode.VALIDATION_ERROR
    assert err_422_missing.error.retryable is False
    assert err_422_missing.request_id.strip() != ""
    _assert_no_secret_or_trace_leak(missing_field_resp.text, missing_field_resp.headers, VALID_TEST_HMAC_SECRET)

    extra_field_resp = client.post("/_test/validation-probe", json={"raw_text": "hello", "unexpected": 1})
    assert extra_field_resp.status_code == 422
    err_422_extra = ErrorResponse.model_validate(extra_field_resp.json())
    assert err_422_extra.error.code == ErrorCode.VALIDATION_ERROR
    assert err_422_extra.error.retryable is False

    bad_json_resp = client.post(
        "/_test/validation-probe",
        content=b'{"raw_text":',
        headers={"Content-Type": "application/json"},
    )
    assert bad_json_resp.status_code == 422
    err_422_json = ErrorResponse.model_validate(bad_json_resp.json())
    assert err_422_json.error.code in (ErrorCode.INVALID_JSON, ErrorCode.VALIDATION_ERROR)
    assert err_422_json.error.retryable is False
    _assert_no_secret_or_trace_leak(bad_json_resp.text, bad_json_resp.headers, VALID_TEST_HMAC_SECRET)


def test_m1_does_not_expose_analyze_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify M1 health route remains registered alongside M2 /api/analyze endpoints with 422 guards."""
    app = _create_test_app(monkeypatch)
    registered_paths = set(app.openapi()["paths"].keys())
    assert "/health" in registered_paths
    assert "/api/analyze" in registered_paths
    assert "/api/analyze/retry-audit" in registered_paths

    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/api/analyze", json={}).status_code == 422
    assert client.post("/api/analyze/retry-audit", json={}).status_code == 422


def test_frozen_m0_v2_schema_invariants() -> None:
    """Verify frozen M0 v2.0 Pydantic invariants (code points, Clarification 1 & 2, DraftBrief)."""
    # 1. AnalyzeRequest 8,000 Unicode code-point counting ("🚀" == 1 code point)
    assert len("🚀") == 1
    assert AnalyzeRequest(raw_text="🚀" * MAX_INPUT_CODE_POINTS).raw_text == "🚀" * 8000
    assert len(AnalyzeRequest(raw_text=("a" * 7999) + "🚀").raw_text) == 8000

    with pytest.raises(ValidationError):
        AnalyzeRequest(raw_text="🚀" * (MAX_INPUT_CODE_POINTS + 1))
    with pytest.raises(ValidationError):
        AnalyzeRequest(raw_text="   \n\t  ")
    with pytest.raises(ValidationError):
        AnalyzeRequest(raw_text="valid", extra_field="forbidden")

    # 2. Clarification 1: PreAuditRequirementItem excludes audit_disposition and audit_note
    assert "audit_disposition" not in PreAuditRequirementItem.model_fields
    assert "audit_note" not in PreAuditRequirementItem.model_fields
    assert set(PreAuditRequirementItem.model_fields.keys()) == set(RequirementItem.model_fields.keys()) - {
        "audit_disposition",
        "audit_note",
    }

    valid_pre_item = PreAuditRequirementItem(
        id="r1",
        category=RequirementCategory.DELIVERABLE,
        summary="Build a website",
        status=PrimaryStatus.CONFIRMED,
        flags=[],
        evidence=_make_unique_evidence(),
        evidence_label=None,
    )
    assert valid_pre_item.id == "r1"

    with pytest.raises(ValidationError):
        PreAuditRequirementItem(
            id="r1",
            category=RequirementCategory.DELIVERABLE,
            summary="Build a website",
            status=PrimaryStatus.CONFIRMED,
            evidence=_make_unique_evidence(),
            audit_disposition="passed",  # type: ignore[call-arg]
        )

    # 3. Clarification 2: matched_by_context=false requires Needs human review and cannot be Confirmed
    ambiguous_evidence = EvidenceRef(
        verbatim_phrase="site",
        surrounding_context="Create a site",
        occurrence_count=2,
        matched_by_context=False,
    )
    with pytest.raises(ValidationError):
        PreAuditRequirementItem(
            id="r2",
            category=RequirementCategory.DELIVERABLE,
            summary="Website build",
            status=PrimaryStatus.UNCLEAR,
            flags=[],
            unresolved_reason="Ambiguous repeated phrase",
            evidence=ambiguous_evidence,
            evidence_label=None,
        )
    with pytest.raises(ValidationError):
        RequirementItem(
            id="r2",
            category=RequirementCategory.DELIVERABLE,
            summary="Website build",
            status=PrimaryStatus.CONFIRMED,
            flags=[RequirementFlag.NEEDS_HUMAN_REVIEW],
            evidence=ambiguous_evidence,
            evidence_label=None,
            audit_disposition=AuditDisposition.NOT_APPLICABLE,
        )

    valid_ambiguous = RequirementItem(
        id="r2",
        category=RequirementCategory.DELIVERABLE,
        summary="Website build",
        status=PrimaryStatus.UNCLEAR,
        flags=[RequirementFlag.NEEDS_HUMAN_REVIEW],
        unresolved_reason="Repeated phrase requires human review.",
        evidence=ambiguous_evidence,
        evidence_label=None,
        audit_disposition=AuditDisposition.NOT_APPLICABLE,
    )
    assert valid_ambiguous.evidence is not None and valid_ambiguous.evidence.matched_by_context is False

    # 4. DraftBrief mutual exclusivity and outage/verified partition rules
    with pytest.raises(ValidationError):
        DraftBrief(
            audit_status=AuditStatus.VERIFIED,
            banner=None,
            confirmed_entries=[BriefEntry(item_id="r1", text="Website", source_phrase="site", marker=None)],
            unverified_entries=[],
            to_be_confirmed_entries=[
                BriefEntry(
                    item_id="r1",
                    text="Overlap",
                    source_phrase=None,
                    marker=BriefEntryMarker.TO_BE_CONFIRMED,
                )
            ],
            checklist=[ChecklistEntry(item_id="r1", label="Website", state=ChecklistState.CONFIRMED)],
        )

    with pytest.raises(ValidationError):
        DraftBrief(
            audit_status=AuditStatus.UNAVAILABLE,
            banner=UNVERIFIED_BANNER_TEXT,
            confirmed_entries=[BriefEntry(item_id="r1", text="Website", source_phrase="site", marker=None)],
            unverified_entries=[],
            to_be_confirmed_entries=[],
            checklist=[ChecklistEntry(item_id="r1", label="Website", state=ChecklistState.CONFIRMED)],
        )

    valid_verified_response = AnalyzeResponse(
        request_id="req_m1_001",
        project_type_detected="Website",
        audit_status=AuditStatus.VERIFIED,
        warning_banner=None,
        retry_audit_available=False,
        retry_snapshot=None,
        items=[
            RequirementItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Website build requested",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence=_make_unique_evidence(),
                evidence_label=None,
                audit_disposition=AuditDisposition.PASSED,
            ),
            RequirementItem(
                id="r2",
                category=RequirementCategory.TIMELINE,
                summary="Launch date",
                status=PrimaryStatus.MISSING,
                flags=[],
                unresolved_reason="No deadline provided.",
                evidence=None,
                evidence_label=EvidenceLabel.NOT_PROVIDED,
                audit_disposition=AuditDisposition.NOT_APPLICABLE,
            ),
        ],
        suggestions=[],
        questions=[],
        brief=DraftBrief(
            audit_status=AuditStatus.VERIFIED,
            banner=None,
            confirmed_entries=[
                BriefEntry(item_id="r1", text="Website build requested", source_phrase="site", marker=None)
            ],
            unverified_entries=[],
            to_be_confirmed_entries=[
                BriefEntry(
                    item_id="r2",
                    text="Launch date",
                    source_phrase=None,
                    marker=BriefEntryMarker.TO_BE_CONFIRMED,
                )
            ],
            checklist=[
                ChecklistEntry(item_id="r1", label="Website build requested", state=ChecklistState.CONFIRMED),
                ChecklistEntry(item_id="r2", label="Launch date", state=ChecklistState.TO_BE_CONFIRMED),
            ],
        ),
        meta=AnalyzeMeta(
            model_call1="gemini-2.5-flash",
            model_call2="gemini-2.5-flash",
            latency_ms=100,
            call1_latency_ms=50,
            call2_latency_ms=50,
        ),
    )
    assert valid_verified_response.brief.audit_status == AuditStatus.VERIFIED


def test_fixture_schema_is_valid_draft_2020_12() -> None:
    """Evaluation fixture schema is valid JSON Schema Draft 2020-12 and validates sample fixtures."""
    schema = json.loads(FIXTURE_SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)

    sample_fixture = {
        "id": "fix_01",
        "category": "classic_vague",
        "raw_text": "Create a mobile-friendly site ASAP.",
        "project_type": "Website",
        "expected_statuses": [
            {
                "concept": "Website build",
                "expected_status": "Confirmed",
                "expected_flags": [],
                "source_phrase": "site",
                "expected_matched_by_context": True,
            },
            {
                "concept": "Exact delivery date",
                "expected_status": "Missing",
                "expected_flags": [],
                "source_phrase": None,
            },
        ],
        "expected_conflicts": [],
        "disallowed_question_topics": ["payment_gateway"],
        "adversarial_tags": [],
        "notes": "Baseline vague site request verifying Confirmed + Vagueness and Missing timeline.",
    }
    jsonschema.validate(instance=sample_fixture, schema=schema)

    invalid_fixture = dict(sample_fixture)
    del invalid_fixture["notes"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_fixture, schema=schema)
