"""Deterministic question ranking and mutually exclusive DraftBrief builder."""

from __future__ import annotations

from typing import Sequence

from app.schemas.contract import (
    UNVERIFIED_BANNER_TEXT,
    AuditDisposition,
    AuditStatus,
    BriefEntry,
    BriefEntryMarker,
    ChecklistEntry,
    ChecklistState,
    ClientQuestion,
    DraftBrief,
    ImpactDimension,
    PrimaryStatus,
    RequirementItem,
)

IMPACT_PRIORITY: dict[ImpactDimension, int] = {
    ImpactDimension.SCOPE: 0,
    ImpactDimension.COST: 1,
    ImpactDimension.DEPENDENCY: 2,
    ImpactDimension.RISK: 3,
    ImpactDimension.SCHEDULE: 4,
    ImpactDimension.ACCEPTANCE: 5,
}


def _question_sort_key(question: ClientQuestion) -> tuple[int, int]:
    """Return stable sort key placing conflict questions first, then highest impact priority."""
    conflict_bucket = 0 if question.is_conflict_question else 1
    highest_impact = min(IMPACT_PRIORITY[area] for area in question.impact_areas)
    return (conflict_bucket, highest_impact)


def rank_questions(
    questions: Sequence[ClientQuestion],
    items: Sequence[RequirementItem],
) -> list[ClientQuestion]:
    """Sort conflict questions first, then by impact priority, and renumber 1..N."""
    _ = items
    ordered = sorted(questions, key=_question_sort_key)
    return [
        question.model_copy(update={"priority_rank": rank})
        for rank, question in enumerate(ordered, start=1)
    ]


def build_draft_brief(
    items: Sequence[RequirementItem],
    audit_status: AuditStatus,
) -> DraftBrief:
    """Build mutually exclusive DraftBrief partitions and a 1-to-1 checklist from final items."""
    confirmed_entries: list[BriefEntry] = []
    unverified_entries: list[BriefEntry] = []
    to_be_confirmed_entries: list[BriefEntry] = []
    checklist: list[ChecklistEntry] = []

    for item in items:
        source_phrase = item.evidence.verbatim_phrase if item.evidence is not None else None

        if item.status == PrimaryStatus.CONFIRMED:
            if audit_status == AuditStatus.UNAVAILABLE:
                raise ValueError(
                    f"Confirmed item {item.id!r} cannot appear when audit_status is unavailable."
                )
            confirmed_entries.append(
                BriefEntry(
                    item_id=item.id,
                    text=item.summary,
                    source_phrase=source_phrase,
                    marker=None,
                )
            )
            checklist.append(
                ChecklistEntry(
                    item_id=item.id,
                    label=item.summary,
                    state=ChecklistState.CONFIRMED,
                )
            )
        elif item.audit_disposition == AuditDisposition.UNAVAILABLE:
            if audit_status == AuditStatus.VERIFIED:
                raise ValueError(
                    f"Unavailable item {item.id!r} cannot appear when audit_status is verified."
                )
            unverified_entries.append(
                BriefEntry(
                    item_id=item.id,
                    text=item.summary,
                    source_phrase=source_phrase,
                    marker=BriefEntryMarker.UNVERIFIED_PENDING_AUDIT,
                )
            )
            checklist.append(
                ChecklistEntry(
                    item_id=item.id,
                    label=item.summary,
                    state=ChecklistState.UNVERIFIED,
                )
            )
        else:
            to_be_confirmed_entries.append(
                BriefEntry(
                    item_id=item.id,
                    text=item.summary,
                    source_phrase=source_phrase,
                    marker=BriefEntryMarker.TO_BE_CONFIRMED,
                )
            )
            checklist.append(
                ChecklistEntry(
                    item_id=item.id,
                    label=item.summary,
                    state=ChecklistState.TO_BE_CONFIRMED,
                )
            )

    banner = UNVERIFIED_BANNER_TEXT if audit_status == AuditStatus.UNAVAILABLE else None
    return DraftBrief(
        audit_status=audit_status,
        banner=banner,
        confirmed_entries=confirmed_entries,
        unverified_entries=unverified_entries,
        to_be_confirmed_entries=to_be_confirmed_entries,
        checklist=checklist,
    )
