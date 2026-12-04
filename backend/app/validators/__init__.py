"""Deterministic Python evidence verification gates."""

from app.validators.verbatim_gate import (
    count_overlapping,
    verify_call1_evidence,
    verify_candidate_item,
)

__all__ = [
    "count_overlapping",
    "verify_call1_evidence",
    "verify_candidate_item",
]
