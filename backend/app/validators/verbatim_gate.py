"""Deterministic Python verbatim evidence verification gate (Clarification 2, zero offsets)."""

from __future__ import annotations

import json
import logging
import re

from app.schemas.contract import (
    Call1CandidateItem,
    Call1Output,
    EvidenceCandidate,
    EvidenceLabel,
    EvidenceRef,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementFlag,
)

logger = logging.getLogger("briefready.verbatim_gate")

REASON_MISSING_EVIDENCE_CANDIDATE = "missing_evidence_candidate"
REASON_PHRASE_NOT_FOUND_IN_SOURCE = "phrase_not_found_in_source"
REASON_CONTEXT_NOT_FOUND_IN_SOURCE = "context_not_found_in_source"
REASON_PHRASE_NOT_FOUND_IN_CONTEXT = "phrase_not_found_in_context"

_SAFE_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_SAFE_ITEM_ID_PATTERN = re.compile(r"^r[1-9][0-9]{0,3}$")

SOURCE_MATCH_FAILED_REASON = (
    "Source evidence could not be matched verbatim against the original input; human review is required."
)
AMBIGUOUS_CONTEXT_REASON = (
    "Matched source phrase or surrounding context appears multiple times and cannot be uniquely isolated; "
    "human review is required before semantic audit."
)


def _sanitize_correlation_id(value: str | None) -> str | None:
    """Return a bounded safe identifier or 'redacted' so logs never echo untrusted text."""
    if not value:
        return None
    stripped = value.strip()
    if _SAFE_CORRELATION_ID_PATTERN.fullmatch(stripped):
        return stripped
    return "redacted"


def _sanitize_item_id(value: str | None) -> str | None:
    """Return strictly allowlisted requirement IDs (e.g. 'r1', 'r123'), redacting all other values."""
    if value is None:
        return None
    if isinstance(value, str) and _SAFE_ITEM_ID_PATTERN.fullmatch(value):
        return value
    return "redacted"


def _classify_evidence_failure_reasons(
    raw_text: str,
    candidate: EvidenceCandidate | None,
) -> list[str]:
    """Return ordered safe diagnostic reason codes explaining why exact evidence failed."""
    if candidate is None:
        return [REASON_MISSING_EVIDENCE_CANDIDATE]

    reasons: list[str] = []
    if candidate.verbatim_phrase not in raw_text:
        reasons.append(REASON_PHRASE_NOT_FOUND_IN_SOURCE)
    if candidate.surrounding_context not in raw_text:
        reasons.append(REASON_CONTEXT_NOT_FOUND_IN_SOURCE)
    if candidate.verbatim_phrase not in candidate.surrounding_context:
        reasons.append(REASON_PHRASE_NOT_FOUND_IN_CONTEXT)
    return reasons


def _emit_evidence_failure_log(
    *,
    request_id: str | None,
    item: Call1CandidateItem,
    reason_codes: list[str],
) -> None:
    """Emit a safe structured diagnostic warning containing only reason codes and IDs."""
    try:
        payload = {
            "event": "verbatim_evidence_verification_failed",
            "request_id": _sanitize_correlation_id(request_id),
            "item_id": _sanitize_item_id(item.id),
            "candidate_status": item.status.value,
            "reason_code": reason_codes[0],
            "reason_codes": reason_codes,
        }
        logger.warning(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    except Exception:
        # Diagnostics must never break request handling.
        pass


def _with_flag(flags: list[RequirementFlag], flag: RequirementFlag) -> list[RequirementFlag]:
    """Return a copy of `flags` containing `flag` without duplicates."""
    if flag in flags:
        return list(flags)
    return [*flags, flag]


def count_overlapping(haystack: str, needle: str) -> int:
    """Count exact overlapping substring occurrences of `needle` in `haystack` (zero normalization)."""
    if not needle:
        return 0
    count = 0
    start = 0
    while True:
        idx = haystack.find(needle, start)
        if idx == -1:
            break
        count += 1
        start = idx + 1
    return count


def verify_candidate_item(
    raw_text: str,
    item: Call1CandidateItem,
    *,
    request_id: str | None = None,
) -> PreAuditRequirementItem:
    """Verify a single Call 1 candidate item against exact `raw_text` without normalization or offsets."""
    if item.status == PrimaryStatus.MISSING:
        return PreAuditRequirementItem(
            id=item.id,
            category=item.category,
            summary=item.summary,
            status=PrimaryStatus.MISSING,
            flags=list(item.flags),
            conflict_id=item.conflict_id,
            conflict_summary=item.conflict_summary,
            unresolved_reason=item.unresolved_reason,
            evidence=None,
            evidence_label=EvidenceLabel.NOT_PROVIDED,
        )

    candidate = item.evidence_candidate
    failure_reasons = _classify_evidence_failure_reasons(raw_text, candidate)
    if failure_reasons:
        _emit_evidence_failure_log(
            request_id=request_id,
            item=item,
            reason_codes=failure_reasons,
        )
        existing_reason = (
            item.unresolved_reason.strip()
            if item.unresolved_reason and item.unresolved_reason.strip()
            else None
        )
        unresolved_reason = (
            f"{SOURCE_MATCH_FAILED_REASON} ({existing_reason})"
            if existing_reason
            else SOURCE_MATCH_FAILED_REASON
        )
        return PreAuditRequirementItem(
            id=item.id,
            category=item.category,
            summary=item.summary,
            status=PrimaryStatus.UNCLEAR,
            flags=_with_flag(item.flags, RequirementFlag.NEEDS_HUMAN_REVIEW),
            conflict_id=item.conflict_id,
            conflict_summary=item.conflict_summary,
            unresolved_reason=unresolved_reason,
            evidence=None,
            evidence_label=EvidenceLabel.SOURCE_MATCH_FAILED,
        )

    assert candidate is not None
    phrase = candidate.verbatim_phrase
    context = candidate.surrounding_context
    occurrence_count = count_overlapping(raw_text, phrase)
    context_count = count_overlapping(raw_text, context)
    phrase_in_context_count = count_overlapping(context, phrase)
    matched_by_context = context_count == 1 and phrase_in_context_count == 1

    evidence = EvidenceRef(
        verbatim_phrase=phrase,
        surrounding_context=context,
        occurrence_count=occurrence_count,
        matched_by_context=matched_by_context,
    )

    if not matched_by_context:
        flags = _with_flag(item.flags, RequirementFlag.NEEDS_HUMAN_REVIEW)
        if item.status == PrimaryStatus.CONFIRMED:
            status = PrimaryStatus.UNCLEAR
            unresolved_reason: str | None = AMBIGUOUS_CONTEXT_REASON
        else:
            status = item.status
            unresolved_reason = item.unresolved_reason
        return PreAuditRequirementItem(
            id=item.id,
            category=item.category,
            summary=item.summary,
            status=status,
            flags=flags,
            conflict_id=item.conflict_id,
            conflict_summary=item.conflict_summary,
            unresolved_reason=unresolved_reason,
            evidence=evidence,
            evidence_label=None,
        )

    return PreAuditRequirementItem(
        id=item.id,
        category=item.category,
        summary=item.summary,
        status=item.status,
        flags=list(item.flags),
        conflict_id=item.conflict_id,
        conflict_summary=item.conflict_summary,
        unresolved_reason=item.unresolved_reason,
        evidence=evidence,
        evidence_label=None,
    )


def verify_call1_evidence(
    raw_text: str,
    call1_output: Call1Output,
    *,
    request_id: str | None = None,
) -> list[PreAuditRequirementItem]:
    """Verify all Call 1 candidate items against exact `raw_text`, returning PreAuditRequirementItem list."""
    return [
        verify_candidate_item(raw_text, item, request_id=request_id)
        for item in call1_output.candidate_items
    ]
