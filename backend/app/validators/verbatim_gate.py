"""Deterministic Python verbatim evidence verification gate (Clarification 2, zero offsets)."""

from __future__ import annotations

from app.schemas.contract import (
    Call1CandidateItem,
    Call1Output,
    EvidenceLabel,
    EvidenceRef,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementFlag,
)

SOURCE_MATCH_FAILED_REASON = (
    "Source evidence could not be matched verbatim against the original input; human review is required."
)
AMBIGUOUS_CONTEXT_REASON = (
    "Matched source phrase or surrounding context appears multiple times and cannot be uniquely isolated; "
    "human review is required before semantic audit."
)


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


def verify_candidate_item(raw_text: str, item: Call1CandidateItem) -> PreAuditRequirementItem:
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
    exact_match_ok = (
        candidate is not None
        and candidate.verbatim_phrase in raw_text
        and candidate.surrounding_context in raw_text
        and candidate.verbatim_phrase in candidate.surrounding_context
    )
    if not exact_match_ok:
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


def verify_call1_evidence(raw_text: str, call1_output: Call1Output) -> list[PreAuditRequirementItem]:
    """Verify all Call 1 candidate items against exact `raw_text`, returning PreAuditRequirementItem list."""
    return [verify_candidate_item(raw_text, item) for item in call1_output.candidate_items]
