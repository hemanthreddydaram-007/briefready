"""Deterministic Call 2 semantic audit merge gate (downgrade-only)."""

from __future__ import annotations

from typing import Optional, Sequence

from pydantic import ValidationError

from app.schemas.contract import (
    AuditDisposition,
    Call2AuditOutput,
    Call2ConflictPair,
    Call2Decision,
    Call2ItemAudit,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementFlag,
    RequirementItem,
)
from app.validators.verbatim_gate import _with_flag

UNAVAILABLE_UNRESOLVED_REASON = (
    "Semantic audit unavailable; this candidate Confirmed item has not been semantically audited."
)
UNAVAILABLE_AUDIT_NOTE = (
    "Call 2 did not complete; retry audit before treating this item as verified."
)


class AuditGateError(ValueError):
    """Raised when Call 2 audit output violates downgrade-only or conflict invariants."""


def _validate_audits_against_candidates(
    pre_audit_items: Sequence[PreAuditRequirementItem],
    audit_output: Call2AuditOutput,
) -> tuple[dict[str, PreAuditRequirementItem], dict[str, Call2ItemAudit]]:
    """Verify Call 2 audits cover every pre-audit Confirmed item exactly once with zero upgrades."""
    items_by_id: dict[str, PreAuditRequirementItem] = {}
    for item in pre_audit_items:
        if item.id in items_by_id:
            raise AuditGateError(f"Duplicate pre-audit item id {item.id!r}.")
        items_by_id[item.id] = item

    eligible_ids = {
        item.id for item in pre_audit_items if item.status == PrimaryStatus.CONFIRMED
    }
    audits_by_id: dict[str, Call2ItemAudit] = {}

    for audit in audit_output.audits:
        if audit.item_id in audits_by_id:
            raise AuditGateError(f"Duplicate Call 2 audit for item_id {audit.item_id!r}.")
        if audit.item_id not in items_by_id:
            raise AuditGateError(f"Call 2 audit references unknown item_id {audit.item_id!r}.")
        if audit.item_id not in eligible_ids:
            raise AuditGateError(
                f"Call 2 cannot audit or upgrade non-Confirmed item {audit.item_id!r}."
            )
        if not isinstance(audit.reason, str) or not audit.reason.strip():
            raise AuditGateError(
                f"Call 2 audit for item_id {audit.item_id!r} requires a non-empty reason."
            )
        if len(audit.reason.strip()) > 500:
            raise AuditGateError(
                f"Call 2 audit reason for item_id {audit.item_id!r} exceeds 500 characters."
            )
        audits_by_id[audit.item_id] = audit

    missing_ids = sorted(eligible_ids - set(audits_by_id.keys()))
    if missing_ids:
        raise AuditGateError(
            f"Call 2 audit omitted eligible Confirmed item(s): {', '.join(missing_ids)}."
        )

    return items_by_id, audits_by_id


def _validate_and_index_conflicts(
    items_by_id: dict[str, PreAuditRequirementItem],
    audits_by_id: dict[str, Call2ItemAudit],
    conflict_pairs: Sequence[Call2ConflictPair],
) -> dict[str, Call2ConflictPair]:
    """Validate conflict_pairs and audit.conflict_id mappings against pre-audit items."""
    item_conflict_map: dict[str, Call2ConflictPair] = {}
    pairs_by_id: dict[str, Call2ConflictPair] = {}

    for pair in conflict_pairs:
        if not pair.conflict_id.strip() or not pair.conflict_summary.strip():
            raise AuditGateError("Conflict pair requires non-empty conflict_id and conflict_summary.")
        if pair.conflict_id in pairs_by_id:
            raise AuditGateError(f"Duplicate conflict_id {pair.conflict_id!r} in conflict_pairs.")
        if len(pair.item_ids) < 2 or len(set(pair.item_ids)) != len(pair.item_ids):
            raise AuditGateError(
                f"Conflict pair {pair.conflict_id!r} must reference >= 2 unique item_ids."
            )
        pairs_by_id[pair.conflict_id] = pair

        for member_id in pair.item_ids:
            member = items_by_id.get(member_id)
            if member is None:
                raise AuditGateError(
                    f"Conflict pair {pair.conflict_id!r} references unknown item_id {member_id!r}."
                )
            if member.status == PrimaryStatus.MISSING:
                raise AuditGateError(
                    f"Conflict pair {pair.conflict_id!r} cannot include Missing item {member_id!r}."
                )
            if member_id in item_conflict_map:
                raise AuditGateError(
                    f"Item {member_id!r} cannot belong to multiple conflict_pairs."
                )
            if member.conflict_id is not None and member.conflict_id != pair.conflict_id:
                raise AuditGateError(
                    f"Item {member_id!r} already belongs to pre-audit conflict {member.conflict_id!r}."
                )
            item_conflict_map[member_id] = pair

        dangling_existing = [
            item.id
            for item in items_by_id.values()
            if item.conflict_id == pair.conflict_id and item.id not in pair.item_ids
        ]
        if dangling_existing:
            raise AuditGateError(
                f"Conflict pair {pair.conflict_id!r} omits existing conflict member(s): {dangling_existing}."
            )

    for audit in audits_by_id.values():
        if audit.conflict_id is None:
            continue
        pair = pairs_by_id.get(audit.conflict_id)
        if pair is None or audit.item_id not in pair.item_ids:
            raise AuditGateError(
                f"Audit for {audit.item_id!r} references invalid conflict_id {audit.conflict_id!r}."
            )
        if audit.decision != Call2Decision.DOWNGRADE:
            raise AuditGateError(
                f"Audit for conflicting item {audit.item_id!r} must use decision DOWNGRADE."
            )

    return item_conflict_map


def _merge_single_item(
    item: PreAuditRequirementItem,
    audit: Optional[Call2ItemAudit],
    conflict_pair: Optional[Call2ConflictPair],
) -> RequirementItem:
    """Merge a single PreAuditRequirementItem with its Call 2 verdict and conflict state."""
    base = {
        "id": item.id,
        "category": item.category,
        "summary": item.summary,
        "evidence": item.evidence,
        "evidence_label": item.evidence_label,
    }

    if conflict_pair is not None:
        flags = _with_flag(item.flags, RequirementFlag.CONFLICT)
        if item.status == PrimaryStatus.CONFIRMED:
            assert audit is not None
            unresolved_reason = (
                audit.reason
                if audit.decision == Call2Decision.DOWNGRADE
                else f"Conflict detected: {conflict_pair.conflict_summary}"
            )
            return RequirementItem(
                **base,
                status=PrimaryStatus.UNCLEAR,
                flags=flags,
                conflict_id=conflict_pair.conflict_id,
                conflict_summary=conflict_pair.conflict_summary,
                unresolved_reason=unresolved_reason,
                audit_disposition=AuditDisposition.DOWNGRADED,
                audit_note=audit.reason,
            )
        return RequirementItem(
            **base,
            status=PrimaryStatus.UNCLEAR,
            flags=flags,
            conflict_id=conflict_pair.conflict_id,
            conflict_summary=conflict_pair.conflict_summary,
            unresolved_reason=item.unresolved_reason,
            audit_disposition=AuditDisposition.NOT_APPLICABLE,
            audit_note=None,
        )

    if item.status == PrimaryStatus.CONFIRMED:
        assert audit is not None
        if audit.decision == Call2Decision.PASS:
            return RequirementItem(
                **base,
                status=PrimaryStatus.CONFIRMED,
                flags=list(item.flags),
                conflict_id=None,
                conflict_summary=None,
                unresolved_reason=None,
                audit_disposition=AuditDisposition.PASSED,
                audit_note=audit.reason,
            )
        return RequirementItem(
            **base,
            status=PrimaryStatus.UNCLEAR,
            flags=_with_flag(item.flags, RequirementFlag.NEEDS_HUMAN_REVIEW),
            conflict_id=None,
            conflict_summary=None,
            unresolved_reason=audit.reason,
            audit_disposition=AuditDisposition.DOWNGRADED,
            audit_note=audit.reason,
        )

    return RequirementItem(
        **base,
        status=item.status,
        flags=list(item.flags),
        conflict_id=item.conflict_id,
        conflict_summary=item.conflict_summary,
        unresolved_reason=item.unresolved_reason,
        audit_disposition=AuditDisposition.NOT_APPLICABLE,
        audit_note=None,
    )


def apply_call2_audit(
    pre_audit_items: Sequence[PreAuditRequirementItem],
    audit_output: Call2AuditOutput,
) -> list[RequirementItem]:
    """Apply Call 2 audit verdicts strictly downgrade-only without mutating evidence or IDs."""
    items_by_id, audits_by_id = _validate_audits_against_candidates(pre_audit_items, audit_output)
    item_conflict_map = _validate_and_index_conflicts(
        items_by_id,
        audits_by_id,
        audit_output.conflict_pairs,
    )

    try:
        return [
            _merge_single_item(
                item,
                audits_by_id.get(item.id),
                item_conflict_map.get(item.id),
            )
            for item in pre_audit_items
        ]
    except ValidationError as exc:
        raise AuditGateError(f"Merged requirement items failed contract validation: {exc}") from exc


def downgrade_for_unavailable_audit(
    pre_audit_items: Sequence[PreAuditRequirementItem],
) -> list[RequirementItem]:
    """Downgrade all pre-audit Confirmed items when Call 2 semantic audit is unavailable."""
    merged: list[RequirementItem] = []
    for item in pre_audit_items:
        if item.status == PrimaryStatus.CONFIRMED:
            merged.append(
                RequirementItem(
                    id=item.id,
                    category=item.category,
                    summary=item.summary,
                    status=PrimaryStatus.UNCLEAR,
                    flags=_with_flag(item.flags, RequirementFlag.NEEDS_HUMAN_REVIEW),
                    conflict_id=None,
                    conflict_summary=None,
                    unresolved_reason=UNAVAILABLE_UNRESOLVED_REASON,
                    evidence=item.evidence,
                    evidence_label=item.evidence_label,
                    audit_disposition=AuditDisposition.UNAVAILABLE,
                    audit_note=UNAVAILABLE_AUDIT_NOTE,
                )
            )
        else:
            merged.append(
                RequirementItem(
                    id=item.id,
                    category=item.category,
                    summary=item.summary,
                    status=item.status,
                    flags=list(item.flags),
                    conflict_id=item.conflict_id,
                    conflict_summary=item.conflict_summary,
                    unresolved_reason=item.unresolved_reason,
                    evidence=item.evidence,
                    evidence_label=item.evidence_label,
                    audit_disposition=AuditDisposition.NOT_APPLICABLE,
                    audit_note=None,
                )
            )
    return merged
