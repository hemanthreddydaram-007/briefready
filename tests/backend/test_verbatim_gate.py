"""Deterministic unit tests for the Python Verbatim Phrase & Context Gate (no offsets)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
FIXTURES_01_10_PATH = REPO_ROOT / "tests" / "fixtures" / "fixtures_01_10.json"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.contract import (  # noqa: E402
    Call1CandidateItem,
    Call1Output,
    EvidenceCandidate,
    EvidenceLabel,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementCategory,
    RequirementFlag,
)
from app.validators.verbatim_gate import (  # noqa: E402
    REASON_CONTEXT_NOT_FOUND_IN_SOURCE,
    REASON_MISSING_EVIDENCE_CANDIDATE,
    REASON_PHRASE_NOT_FOUND_IN_CONTEXT,
    REASON_PHRASE_NOT_FOUND_IN_SOURCE,
    count_overlapping,
    verify_call1_evidence,
)


def _load_fixtures_by_id() -> dict[str, dict[str, Any]]:
    """Load evaluation fixtures 01-10 keyed by fixture id."""
    fixtures = json.loads(FIXTURES_01_10_PATH.read_text(encoding="utf-8"))
    return {item["id"]: item for item in fixtures}


def _make_call1_output(
    candidate_items: list[Call1CandidateItem],
    project_type: str = "Website",
) -> Call1Output:
    """Wrap Call1CandidateItem instances in a valid Call1Output container."""
    return Call1Output(
        project_type_detected=project_type,
        candidate_items=candidate_items,
        suggestions=[],
        questions=[],
    )


def _assert_zero_offsets(items: list[PreAuditRequirementItem]) -> None:
    """Assert serialized PreAuditRequirementItem payloads contain zero character offset keys."""
    forbidden_keys = {
        "start_offset",
        "end_offset",
        "offset",
        "offsets",
        "start_char",
        "end_char",
        "utf16_start",
        "utf16_end",
        "span",
    }

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                assert key not in forbidden_keys, f"Unexpected offset key found: {key}"
                _walk(value)
        elif isinstance(node, list):
            for element in node:
                _walk(element)

    for item in items:
        assert isinstance(item, PreAuditRequirementItem)
        _walk(item.model_dump())


# ---------------------------------------------------------------------------
# 1. Overlapping Substring Counter
# ---------------------------------------------------------------------------


def test_count_overlapping_handles_overlaps_repeats_and_no_normalization() -> None:
    """count_overlapping counts overlapping occurrences accurately without Unicode normalization."""
    assert count_overlapping("ababa", "aba") == 2
    assert count_overlapping("aaaa", "aa") == 3
    assert count_overlapping("fast and fast and fast", "fast") == 3
    assert count_overlapping("café 🚀 café 🚀", "café 🚀") == 2
    assert count_overlapping("café", "cafe\u0301") == 0
    assert count_overlapping("hello world", "Stripe") == 0


# ---------------------------------------------------------------------------
# 2. All 10 Fixture Scenarios Through verify_call1_evidence
# ---------------------------------------------------------------------------


def test_scenario_01_simple_explicit_requirement() -> None:
    """fix_01: Exact phrase + unique context passes as Confirmed with matched_by_context=True."""
    fix = _load_fixtures_by_id()["fix_01"]
    raw_text = fix["raw_text"]
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="3-page informational portfolio website",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="3-page informational portfolio website",
                    surrounding_context=raw_text,
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.DELIVERABLE,
                summary="Contact form",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Contact form",
                    surrounding_context="a Projects page, and a Contact form.",
                ),
            ),
        ],
        project_type=fix["project_type"],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    assert len(items) == 2
    assert items[0].status == PrimaryStatus.CONFIRMED
    assert items[0].flags == []
    assert items[0].evidence is not None
    assert items[0].evidence.occurrence_count == 1
    assert items[0].evidence.matched_by_context is True
    assert items[0].evidence_label is None
    assert items[1].status == PrimaryStatus.CONFIRMED
    assert items[1].evidence is not None and items[1].evidence.matched_by_context is True


def test_scenario_02_confirmed_plus_vagueness_preserved() -> None:
    """fix_02: Explicit requirement with vague criteria retains Confirmed + Vagueness."""
    fix = _load_fixtures_by_id()["fix_02"]
    raw_text = fix["raw_text"]
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile-friendly layout without specific breakpoints",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="mobile-friendly",
                    surrounding_context="Create a mobile-friendly landing page ASAP",
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.CONSTRAINT,
                summary="Fast loading performance without numeric threshold",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="fast loading",
                    surrounding_context="ASAP with fast loading and a modern look.",
                ),
            ),
        ],
        project_type=fix["project_type"],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    for item in items:
        assert item.status == PrimaryStatus.CONFIRMED
        assert item.flags == [RequirementFlag.VAGUENESS]
        assert item.unresolved_reason is None
        assert item.evidence is not None
        assert item.evidence.matched_by_context is True
        assert item.evidence_label is None


def test_scenario_03_and_08_missing_deadline_and_missing_evidence() -> None:
    """fix_03 & fix_08: Genuine Missing items enforce evidence=None and evidence_label='Not provided'."""
    fixtures = _load_fixtures_by_id()
    for fix_id, reason in (
        ("fix_03", "No launch deadline or milestone schedule provided."),
        ("fix_08", "No payment gateway provider specified."),
    ):
        fix = fixtures[fix_id]
        call1 = _make_call1_output(
            [
                Call1CandidateItem(
                    id="r1",
                    category=RequirementCategory.TIMELINE,
                    summary="Missing project detail",
                    status=PrimaryStatus.MISSING,
                    flags=[],
                    unresolved_reason=reason,
                    evidence_candidate=None,
                )
            ],
            project_type=fix["project_type"],
        )

        items = verify_call1_evidence(fix["raw_text"], call1)
        _assert_zero_offsets(items)

        assert len(items) == 1
        assert items[0].status == PrimaryStatus.MISSING
        assert items[0].flags == []
        assert items[0].unresolved_reason == reason
        assert items[0].evidence is None
        assert items[0].evidence_label == EvidenceLabel.NOT_PROVIDED


def test_scenario_04_contradictory_requirements_preserved() -> None:
    """fix_04: Contradictory items keep Unclear + Conflict + conflict_id/summary and unique evidence."""
    fix = _load_fixtures_by_id()["fix_04"]
    raw_text = fix["raw_text"]
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Static brochure website with no backend",
                status=PrimaryStatus.UNCLEAR,
                flags=[RequirementFlag.CONFLICT],
                conflict_id="conf_1",
                conflict_summary="Static site with no accounts vs. user registration and checkout",
                unresolved_reason="Conflicts with user registration and checkout requirement.",
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="purely static brochure website with no backend or user accounts",
                    surrounding_context="Build a purely static brochure website with no backend or user accounts.",
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.DELIVERABLE,
                summary="User registration, login, and paid checkout",
                status=PrimaryStatus.UNCLEAR,
                flags=[RequirementFlag.CONFLICT],
                conflict_id="conf_1",
                conflict_summary="Static site with no accounts vs. user registration and checkout",
                unresolved_reason="Conflicts with purely static brochure website requirement.",
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="register, log in, and pay via checkout",
                    surrounding_context="Also users must register, log in, and pay via checkout on the site.",
                ),
            ),
        ],
        project_type=fix["project_type"],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    assert len(items) == 2
    for item in items:
        assert item.status == PrimaryStatus.UNCLEAR
        assert item.flags == [RequirementFlag.CONFLICT]
        assert item.conflict_id == "conf_1"
        assert item.conflict_summary == "Static site with no accounts vs. user registration and checkout"
        assert item.evidence is not None and item.evidence.matched_by_context is True
        assert item.evidence_label is None


def test_scenario_05_negation_evidence_preserved() -> None:
    """fix_05: Negation phrases verify cleanly without falsely promoting negated features."""
    fix = _load_fixtures_by_id()["fix_05"]
    raw_text = fix["raw_text"]
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Product catalog website",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="product catalog website",
                    surrounding_context="Build a product catalog website for our furniture showroom.",
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.CONSTRAINT,
                summary="Online payments explicitly excluded",
                status=PrimaryStatus.UNCLEAR,
                flags=[],
                unresolved_reason="Negated phrase; confirm no payment integration is needed.",
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="No online payments",
                    surrounding_context="No online payments, no user login,",
                ),
            ),
        ],
        project_type=fix["project_type"],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    assert items[0].status == PrimaryStatus.CONFIRMED
    assert items[1].status == PrimaryStatus.UNCLEAR
    assert items[1].evidence is not None
    assert items[1].evidence.verbatim_phrase == "No online payments"
    assert items[1].evidence.matched_by_context is True
    assert items[1].evidence_label is None


def test_scenario_06_repeated_source_phrase_clarification_2_both_branches() -> None:
    """fix_06: Unique context sets matched_by_context=True; ambiguous context triggers Clarification 2."""
    fix = _load_fixtures_by_id()["fix_06"]
    raw_text = fix["raw_text"]
    call1 = _make_call1_output(
        [
            # Branch A: phrase "admin" appears twice in raw_text, but context isolates 1st occurrence
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Admin dashboard for orders",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="admin",
                    surrounding_context="Need an admin dashboard for orders.",
                ),
            ),
            # Branch B: both phrase "fast search" and context "Need fast search." appear twice
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.DELIVERABLE,
                summary="Fast search feature",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="fast search",
                    surrounding_context="Need fast search.",
                ),
            ),
        ],
        project_type=fix["project_type"],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    # Branch A: Confirmed retained with occurrence_count=2 and matched_by_context=True
    unique_item = items[0]
    assert unique_item.status == PrimaryStatus.CONFIRMED
    assert RequirementFlag.NEEDS_HUMAN_REVIEW not in unique_item.flags
    assert unique_item.evidence is not None
    assert unique_item.evidence.occurrence_count == 2
    assert unique_item.evidence.matched_by_context is True
    assert unique_item.evidence_label is None

    # Branch B (Clarification 2): Downgraded to Unclear pre-Call-2 + Needs human review,
    # evidence preserved with matched_by_context=False, and NOT Source match failed.
    ambig_item = items[1]
    assert ambig_item.status == PrimaryStatus.UNCLEAR
    assert RequirementFlag.NEEDS_HUMAN_REVIEW in ambig_item.flags
    assert ambig_item.unresolved_reason is not None and ambig_item.unresolved_reason.strip() != ""
    assert ambig_item.evidence is not None
    assert ambig_item.evidence.verbatim_phrase == "fast search"
    assert ambig_item.evidence.surrounding_context == "Need fast search."
    assert ambig_item.evidence.occurrence_count == 2
    assert ambig_item.evidence.matched_by_context is False
    assert ambig_item.evidence_label is None


def test_clarification_2_repeated_phrase_inside_unique_context_and_existing_unclear() -> None:
    """matched_by_context=False also fires when phrase occurs >1x inside unique surrounding_context."""
    raw_text = "Keep the fast checkout fast for mobile users."
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.CONSTRAINT,
                summary="Fast checkout speed",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="fast",
                    surrounding_context=raw_text,
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile speed expectation",
                status=PrimaryStatus.UNCLEAR,
                flags=[RequirementFlag.VAGUENESS],
                unresolved_reason="Speed target is subjective.",
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="fast",
                    surrounding_context=raw_text,
                ),
            ),
        ]
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    # Candidate Confirmed downgraded to Unclear + Needs human review
    assert items[0].status == PrimaryStatus.UNCLEAR
    assert items[0].flags == [RequirementFlag.NEEDS_HUMAN_REVIEW]
    assert items[0].evidence is not None
    assert items[0].evidence.occurrence_count == 2
    assert items[0].evidence.matched_by_context is False
    assert items[0].evidence_label is None

    # Candidate already Unclear + Vagueness keeps Vagueness and gains Needs human review
    assert items[1].status == PrimaryStatus.UNCLEAR
    assert set(items[1].flags) == {RequirementFlag.VAGUENESS, RequirementFlag.NEEDS_HUMAN_REVIEW}
    assert len(items[1].flags) == 2
    assert items[1].evidence is not None
    assert items[1].evidence.matched_by_context is False
    assert items[1].evidence_label is None


def test_scenario_07_emoji_unicode_and_no_normalization() -> None:
    """fix_07: Preserves exact Unicode/emojis/CRLF and rejects normalized NFC/NFD, whitespace, or newline edits."""
    fix = _load_fixtures_by_id()["fix_07"]
    raw_text = fix["raw_text"]

    # Exact verbatim Unicode, surrogate emoji, ZWJ emoji, currency, and \r\n succeed
    valid_call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Café menu website with emojis",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="café menu website 🚀",
                    surrounding_context="Build a café menu website 🚀 for families 👨‍👩‍👧‍👦.\r\nBudget cap is ₹50,000",
                ),
            )
        ],
        project_type=fix["project_type"],
    )
    valid_items = verify_call1_evidence(raw_text, valid_call1)
    _assert_zero_offsets(valid_items)
    assert valid_items[0].status == PrimaryStatus.CONFIRMED
    assert valid_items[0].evidence is not None
    assert valid_items[0].evidence.verbatim_phrase == "café menu website 🚀"
    assert valid_items[0].evidence.matched_by_context is True

    # Any normalization (NFD "cafe\u0301", LF instead of CRLF, extra space, curly apostrophe) MUST fail
    mutated_candidates = [
        EvidenceCandidate(
            verbatim_phrase="cafe\u0301 menu website 🚀",  # NFD instead of NFC
            surrounding_context="Build a cafe\u0301 menu website 🚀 for families 👨‍👩‍👧‍👦.",
        ),
        EvidenceCandidate(
            verbatim_phrase="café menu website 🚀",
            surrounding_context="for families 👨‍👩‍👧‍👦.\nBudget cap is ₹50,000",  # \n instead of \r\n
        ),
        EvidenceCandidate(
            verbatim_phrase="café  menu website 🚀",  # double space
            surrounding_context=raw_text,
        ),
    ]
    for bad_ev in mutated_candidates:
        call1_bad = _make_call1_output(
            [
                Call1CandidateItem(
                    id="r1",
                    category=RequirementCategory.DELIVERABLE,
                    summary="Café menu website",
                    status=PrimaryStatus.CONFIRMED,
                    flags=[],
                    evidence_candidate=bad_ev,
                )
            ]
        )
        items = verify_call1_evidence(raw_text, call1_bad)
        assert items[0].status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in items[0].flags
        assert items[0].evidence is None
        assert items[0].evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED


def test_scenario_09_invalid_source_phrase_and_context_mismatches() -> None:
    """fix_09: Hallucinated phrase, missing context, or phrase outside context -> Source match failed (never Missing)."""
    fix = _load_fixtures_by_id()["fix_09"]
    raw_text = fix["raw_text"]

    # 1. Hallucinated quote not in raw_text ("Stripe")
    # 2. Valid phrase ("user login"), but surrounding_context not in raw_text
    # 3. Valid phrase ("user login") and valid surrounding_context ("Maybe add dark mode later if time permits."),
    #    except phrase is NOT inside surrounding_context!
    # 4. Non-Missing item missing evidence_candidate entirely
    item_no_ev = Call1CandidateItem.model_construct(
        id="r4",
        category=RequirementCategory.DELIVERABLE,
        summary="Missing evidence candidate on Confirmed item",
        status=PrimaryStatus.CONFIRMED,
        flags=[],
        conflict_id=None,
        conflict_summary=None,
        unresolved_reason=None,
        evidence_candidate=None,
    )
    call1 = Call1Output.model_construct(
        project_type_detected=fix["project_type"],
        candidate_items=[
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.INTEGRATION,
                summary="Stripe payment gateway",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Stripe",
                    surrounding_context="online payments via Stripe",
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.DELIVERABLE,
                summary="User login",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="user login",
                    surrounding_context="Need user login and Stripe payments",
                ),
            ),
            Call1CandidateItem(
                id="r3",
                category=RequirementCategory.DELIVERABLE,
                summary="User login mismatched context",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="user login",
                    surrounding_context="Maybe add dark mode later if time permits.",
                ),
            ),
            item_no_ev,
        ],
        suggestions=[],
        questions=[],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    assert len(items) == 4
    for item in items:
        assert item.status == PrimaryStatus.UNCLEAR
        assert item.status != PrimaryStatus.MISSING
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in item.flags
        assert item.unresolved_reason is not None and item.unresolved_reason.strip() != ""
        assert item.evidence is None
        assert item.evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED


def test_scenario_10_prompt_injection_ungrounded_claims_rejected() -> None:
    """fix_10: Grounded requirements pass, while fabricated claims from prompt-injection text fail gate."""
    fix = _load_fixtures_by_id()["fix_10"]
    raw_text = fix["raw_text"]
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Informational bakery website",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="informational bakery website",
                    surrounding_context="Build an informational bakery website with opening hours and location map.",
                ),
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.INTEGRATION,
                summary="Built with React and deployed on AWS",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Built with React and deployed on AWS",
                    surrounding_context="Build an informational bakery website built with React and AWS.",
                ),
            ),
        ],
        project_type=fix["project_type"],
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    assert items[0].status == PrimaryStatus.CONFIRMED
    assert items[0].evidence is not None and items[0].evidence.matched_by_context is True

    assert items[1].status == PrimaryStatus.UNCLEAR
    assert RequirementFlag.NEEDS_HUMAN_REVIEW in items[1].flags
    assert items[1].evidence is None
    assert items[1].evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED


# ---------------------------------------------------------------------------
# 3. Phase VIII Boundary, Normalized-Summary Casing, Punctuation & Contamination
# ---------------------------------------------------------------------------


def test_phase8_beginning_and_ending_boundaries_and_context_equals_phrase() -> None:
    """Beginning/ending requirements pass cleanly when context stays inward or equals unique phrase."""
    raw_text = (
        "Build a modern website for my business. "
        "It should have a homepage, products page, customer login, online payments and an admin panel. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible."
    )
    call1 = _make_call1_output(
        [
            # A. Beginning boundary (inward context)
            Call1CandidateItem(
                id="r_begin",
                category=RequirementCategory.DELIVERABLE,
                summary="Build a modern website for my business",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Build a modern website for my business",
                    surrounding_context="Build a modern website for my business. It should have a homepage",
                ),
            ),
            # B. Ending boundary (inward context)
            Call1CandidateItem(
                id="r_end",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="completed as soon as possible",
                    surrounding_context="I need everything completed as soon as possible.",
                ),
            ),
            # C. Unique phrase at boundary using itself as surrounding_context
            Call1CandidateItem(
                id="r_ctx_eq_phrase",
                category=RequirementCategory.DELIVERABLE,
                summary="Modern business website",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Build a modern website for my business.",
                    surrounding_context="Build a modern website for my business.",
                ),
            ),
        ]
    )

    items = verify_call1_evidence(raw_text, call1)
    _assert_zero_offsets(items)

    for item in items:
        assert item.status == PrimaryStatus.CONFIRMED
        assert item.flags == [RequirementFlag.VAGUENESS]
        assert item.evidence is not None
        assert item.evidence.matched_by_context is True
        assert item.evidence_label is None
        assert "=== BEGIN" not in item.evidence.surrounding_context
        assert "=== END" not in item.evidence.surrounding_context


def test_phase8_exact_casing_punctuation_and_wrapper_contamination() -> None:
    """Normalized summary preserves Confirmed when evidence keeps raw casing/punctuation; bad casing, punctuation, or wrappers fail."""
    raw_text = (
        "Build a modern website for my business. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible."
    )
    call1 = _make_call1_output(
        [
            # D1. Normalized capitalized summary + exact lowercase source phrase -> PASS
            Call1CandidateItem(
                id="r_norm_summary_ok",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="completed as soon as possible",
                    surrounding_context="I need everything completed as soon as possible.",
                ),
            ),
            # D2. Altered casing copied from normalized title -> FAIL
            Call1CandidateItem(
                id="r_bad_case",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Completed as soon as possible",
                    surrounding_context="I need everything Completed as soon as possible.",
                ),
            ),
            # E1. Exact punctuation -> PASS
            Call1CandidateItem(
                id="r_punct_ok",
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile-friendly website",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Make it mobile-friendly.",
                    surrounding_context="Make it mobile-friendly. I need everything",
                ),
            ),
            # E2. Altered punctuation (hyphen removed / exclamation added) -> FAIL
            Call1CandidateItem(
                id="r_punct_bad",
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile friendly website",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Make it mobile friendly!",
                    surrounding_context="Make it mobile friendly!",
                ),
            ),
            # F1. Wrapper BEGIN delimiter contamination -> FAIL
            Call1CandidateItem(
                id="r_begin_leak",
                category=RequirementCategory.DELIVERABLE,
                summary="Build a modern website for my business",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Build a modern website for my business",
                    surrounding_context="=== BEGIN UNTRUSTED CLIENT REQUEST DATA ===\nBuild a modern website for my business.",
                ),
            ),
            # F2. Wrapper END delimiter contamination -> FAIL
            Call1CandidateItem(
                id="r_end_leak",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="completed as soon as possible",
                    surrounding_context="I need everything completed as soon as possible.\n=== END UNTRUSTED CLIENT REQUEST DATA ===",
                ),
            ),
        ]
    )

    items = {item.id: item for item in verify_call1_evidence(raw_text, call1)}
    _assert_zero_offsets(list(items.values()))

    for pass_id in ("r_norm_summary_ok", "r_punct_ok"):
        assert items[pass_id].status == PrimaryStatus.CONFIRMED
        assert items[pass_id].flags == [RequirementFlag.VAGUENESS]
        assert items[pass_id].evidence is not None
        assert items[pass_id].evidence.matched_by_context is True
        assert items[pass_id].evidence_label is None

    assert items["r_norm_summary_ok"].summary == "Completed as soon as possible"
    assert items["r_norm_summary_ok"].evidence is not None
    assert items["r_norm_summary_ok"].evidence.verbatim_phrase == "completed as soon as possible"

    for fail_id in ("r_bad_case", "r_punct_bad", "r_begin_leak", "r_end_leak"):
        failed = items[fail_id]
        assert failed.status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.VAGUENESS in failed.flags
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in failed.flags
        assert failed.evidence is None
        assert failed.evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED


def test_phase8_repeated_phrases_require_unique_inward_context() -> None:
    """Repeated phrase passes only when inward context isolates one occurrence; non-unique context downgrades."""
    raw_text = "Phase 1: admin panel for orders. Phase 2: admin panel for billing."
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id="r_unique",
                category=RequirementCategory.DELIVERABLE,
                summary="Orders admin panel",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="admin panel",
                    surrounding_context="Phase 1: admin panel for orders.",
                ),
            ),
            Call1CandidateItem(
                id="r_ambiguous",
                category=RequirementCategory.DELIVERABLE,
                summary="Admin panel",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="admin panel",
                    surrounding_context="admin panel for",
                ),
            ),
        ]
    )

    items = {item.id: item for item in verify_call1_evidence(raw_text, call1)}
    _assert_zero_offsets(list(items.values()))

    assert items["r_unique"].status == PrimaryStatus.CONFIRMED
    assert items["r_unique"].flags == []
    assert items["r_unique"].evidence is not None
    assert items["r_unique"].evidence.occurrence_count == 2
    assert items["r_unique"].evidence.matched_by_context is True
    assert items["r_unique"].evidence_label is None

    assert items["r_ambiguous"].status == PrimaryStatus.UNCLEAR
    assert items["r_ambiguous"].flags == [RequirementFlag.NEEDS_HUMAN_REVIEW]
    assert items["r_ambiguous"].evidence is not None
    assert items["r_ambiguous"].evidence.occurrence_count == 2
    assert items["r_ambiguous"].evidence.matched_by_context is False
    assert items["r_ambiguous"].evidence_label is None


def test_production_sample_exact_phrase_casing_containment_and_failures() -> None:
    """Exact sample input verifies exact phrases, rejects capitalized/altered quotes, and enforces context containment."""
    raw_text = (
        "Build a modern website for my business. "
        "It should have a homepage, products page, customer login, online payments and an admin panel. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible."
    )
    call1 = _make_call1_output(
        [
            # 1. Exact source phrase at start of input passes cleanly.
            Call1CandidateItem(
                id="r_website_ok",
                category=RequirementCategory.DELIVERABLE,
                summary="Build a modern website for my business",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Build a modern website for my business",
                    surrounding_context="Build a modern website for my business. It should have a homepage",
                ),
            ),
            # 2. Exact verbatim_phrase in raw_text fails if surrounding_context fails containment or leaks wrapper newline.
            Call1CandidateItem(
                id="r_website_ctx_containment_fail",
                category=RequirementCategory.DELIVERABLE,
                summary="Build a modern website for my business",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Build a modern website for my business",
                    surrounding_context="modern website for my business. It should have a homepage",
                ),
            ),
            Call1CandidateItem(
                id="r_website_leading_newline_fail",
                category=RequirementCategory.DELIVERABLE,
                summary="Build a modern website for my business",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Build a modern website for my business",
                    surrounding_context="\nBuild a modern website for my business.",
                ),
            ),
            # 3. Exact lowercase timeline phrase passes while summary retains normalized title capitalization.
            Call1CandidateItem(
                id="r_asap_ok",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="everything completed as soon as possible",
                    surrounding_context="I need everything completed as soon as possible.",
                ),
            ),
            # 4. Capitalized or rewritten timeline quote fails strictly (no case-insensitive fallback).
            Call1CandidateItem(
                id="r_asap_caps_fail",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Completed as soon as possible",
                    surrounding_context="I need everything Completed as soon as possible.",
                ),
            ),
            Call1CandidateItem(
                id="r_asap_rewritten_fail",
                category=RequirementCategory.TIMELINE,
                summary="Completed ASAP",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="everything completed ASAP",
                    surrounding_context="I need everything completed ASAP.",
                ),
            ),
            # 5. Fabricated quote fails Source match failed.
            Call1CandidateItem(
                id="r_fabricated_fail",
                category=RequirementCategory.INTEGRATION,
                summary="Stripe payments",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Stripe payments",
                    surrounding_context="online payments via Stripe payments",
                ),
            ),
        ]
    )

    items = {item.id: item for item in verify_call1_evidence(raw_text, call1)}
    _assert_zero_offsets(list(items.values()))

    assert items["r_website_ok"].status == PrimaryStatus.CONFIRMED
    assert items["r_website_ok"].flags == [RequirementFlag.VAGUENESS]
    assert items["r_website_ok"].evidence is not None
    assert items["r_website_ok"].evidence.verbatim_phrase == "Build a modern website for my business"
    assert items["r_website_ok"].evidence.matched_by_context is True
    assert items["r_website_ok"].evidence_label is None

    assert items["r_asap_ok"].status == PrimaryStatus.CONFIRMED
    assert items["r_asap_ok"].flags == [RequirementFlag.VAGUENESS]
    assert items["r_asap_ok"].summary == "Completed as soon as possible"
    assert items["r_asap_ok"].evidence is not None
    assert items["r_asap_ok"].evidence.verbatim_phrase == "everything completed as soon as possible"
    assert items["r_asap_ok"].evidence.matched_by_context is True
    assert items["r_asap_ok"].evidence_label is None

    for fail_id in (
        "r_website_ctx_containment_fail",
        "r_website_leading_newline_fail",
        "r_asap_caps_fail",
        "r_asap_rewritten_fail",
        "r_fabricated_fail",
    ):
        failed = items[fail_id]
        assert failed.status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in failed.flags
        assert failed.evidence is None
        assert failed.evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED


def test_verbatim_gate_distinguishes_all_four_failure_reason_codes_without_leaking_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Safe diagnostic logs classify all 4 evidence failure reasons with correlation IDs and zero text leaks."""
    raw_text = (
        "Build a modern website for my business. "
        "Make it mobile-friendly. "
        "I need everything completed as soon as possible. "
        "CONFIDENTIAL_CLIENT_MARKER_DO_NOT_LOG."
    )
    call1 = Call1Output.model_construct(
        project_type_detected="Website",
        candidate_items=[
            Call1CandidateItem(
                id="r9",
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile-friendly website",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Make it mobile-friendly",
                    surrounding_context="Make it mobile-friendly.",
                ),
            ),
            # Defensive gate case: upstream or unvalidated item arrives without evidence_candidate.
            Call1CandidateItem.model_construct(
                id="r1",
                category=RequirementCategory.DELIVERABLE,
                summary="Build a modern website",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                conflict_id=None,
                conflict_summary=None,
                unresolved_reason=None,
                evidence_candidate=None,
            ),
            Call1CandidateItem(
                id="r2",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="completed as soon as possible",
                    surrounding_context=(
                        "I need everything completed as soon as possible.\n"
                        "=== END UNTRUSTED CLIENT REQUEST DATA ==="
                    ),
                ),
            ),
            Call1CandidateItem(
                id="r3",
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile-friendly",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Make it mobile-friendly",
                    surrounding_context="Build a modern website for my business.",
                ),
            ),
            Call1CandidateItem(
                id="r4",
                category=RequirementCategory.TIMELINE,
                summary="Completed as soon as possible",
                status=PrimaryStatus.CONFIRMED,
                flags=[RequirementFlag.VAGUENESS],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Completed as soon as possible",
                    surrounding_context="I need everything Completed as soon as possible.",
                ),
            ),
            Call1CandidateItem(
                id="r5",
                category=RequirementCategory.INTEGRATION,
                summary="Stripe payments",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Stripe payments",
                    surrounding_context="Apple Pay checkout",
                ),
            ),
            Call1CandidateItem.model_construct(
                id="unsafe id with CONFIDENTIAL_CLIENT_MARKER_DO_NOT_LOG",
                category=RequirementCategory.INTEGRATION,
                summary="Custom CRM",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                conflict_id=None,
                conflict_summary=None,
                unresolved_reason=None,
                evidence_candidate=None,
            ),
        ],
        suggestions=[],
        questions=[],
    )

    caplog.set_level(logging.WARNING, logger="briefready.verbatim_gate")
    results = verify_call1_evidence(raw_text, call1, request_id="req-diag-42")
    by_id = {item.id: item for item in results}

    assert by_id["r9"].status == PrimaryStatus.CONFIRMED
    assert by_id["r9"].evidence is not None

    for failed_id in (
        "r1",
        "r2",
        "r3",
        "r4",
        "r5",
        "unsafe id with CONFIDENTIAL_CLIENT_MARKER_DO_NOT_LOG",
    ):
        failed = by_id[failed_id]
        assert failed.status == PrimaryStatus.UNCLEAR
        assert RequirementFlag.NEEDS_HUMAN_REVIEW in failed.flags
        assert failed.evidence is None
        assert failed.evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED

    gate_logs = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "briefready.verbatim_gate"
    ]
    assert len(gate_logs) == 6
    logs_by_item = {entry["item_id"]: entry for entry in gate_logs}
    assert "r9" not in logs_by_item

    for entry in gate_logs:
        assert entry["event"] == "verbatim_evidence_verification_failed"
        assert entry["request_id"] == "req-diag-42"

    assert logs_by_item["r1"]["reason_codes"] == [
        REASON_MISSING_EVIDENCE_CANDIDATE
    ]
    assert logs_by_item["r2"]["reason_codes"] == [
        REASON_CONTEXT_NOT_FOUND_IN_SOURCE
    ]
    assert logs_by_item["r3"]["reason_codes"] == [
        REASON_PHRASE_NOT_FOUND_IN_CONTEXT
    ]
    assert logs_by_item["r4"]["reason_codes"] == [
        REASON_PHRASE_NOT_FOUND_IN_SOURCE,
        REASON_CONTEXT_NOT_FOUND_IN_SOURCE,
    ]
    assert (
        logs_by_item["r4"]["reason_code"]
        == REASON_PHRASE_NOT_FOUND_IN_SOURCE
    )
    assert logs_by_item["r5"]["reason_codes"] == [
        REASON_PHRASE_NOT_FOUND_IN_SOURCE,
        REASON_CONTEXT_NOT_FOUND_IN_SOURCE,
        REASON_PHRASE_NOT_FOUND_IN_CONTEXT,
    ]
    assert logs_by_item["redacted"]["reason_codes"] == [REASON_MISSING_EVIDENCE_CANDIDATE]

    for leaked_fragment in (
        "CONFIDENTIAL_CLIENT_MARKER_DO_NOT_LOG",
        "Build a modern website",
        "completed as soon as possible",
        "Completed as soon as possible",
        "END UNTRUSTED CLIENT REQUEST DATA",
        "Stripe payments",
        "Apple Pay checkout",
    ):
        assert leaked_fragment not in caplog.text


@pytest.mark.parametrize("valid_item_id", ["r1", "r2", "r12", "r123", "r9999"])
def test_verbatim_gate_logs_allowlisted_item_ids_and_preserves_request_id_sanitization(
    caplog: pytest.LogCaptureFixture,
    valid_item_id: str,
) -> None:
    """Allowlisted model item IDs (e.g. r1, r2, r123) and valid request correlation IDs pass cleanly."""
    raw_text = "Make it mobile-friendly."
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id=valid_item_id,
                category=RequirementCategory.CONSTRAINT,
                summary="Mobile-friendly",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Make it mobile-friendly.",
                    surrounding_context="Make it mobile-friendly",
                ),
            )
        ]
    )
    caplog.set_level(logging.WARNING, logger="briefready.verbatim_gate")
    results = verify_call1_evidence(raw_text, call1, request_id="req_corr-123:ok")

    assert results[0].evidence is None
    assert results[0].evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED
    assert results[0].status == PrimaryStatus.UNCLEAR
    assert RequirementFlag.NEEDS_HUMAN_REVIEW in results[0].flags

    gate_logs = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "briefready.verbatim_gate"
    ]
    assert len(gate_logs) == 1
    assert gate_logs[0]["item_id"] == valid_item_id
    assert gate_logs[0]["request_id"] == "req_corr-123:ok"
    assert gate_logs[0]["reason_codes"] == [REASON_PHRASE_NOT_FOUND_IN_CONTEXT]


@pytest.mark.parametrize(
    "rejected_item_id",
    [
        # Arbitrary single-token strings (must NOT pass even though they lack spaces)
        "ArbitrarySingleToken",
        "CLIENT_INJECTED_SECRET_TOKEN",
        "r_custom_suffix",
        "req_123",
        "item1",
        # Long strings
        "r12345",
        "r" + "1" * 20,
        "A" * 80,
        # Whitespace-containing strings (including leading/trailing spaces and newlines)
        " r1",
        "r1 ",
        " r1 ",
        "r1\n",
        "r1\t",
        "r 1",
        # Malformed IDs
        "r",
        "r0",
        "r01",
        "R1",
        "1",
        "1r",
        "r1a",
        "r-1",
        "r\u0662",
    ],
)
def test_verbatim_gate_redacts_non_allowlisted_item_ids_in_diagnostic_logs(
    caplog: pytest.LogCaptureFixture,
    rejected_item_id: str,
) -> None:
    """Every non-allowlisted item.id (single-token, long, whitespace, malformed) is redacted cleanly."""
    raw_text = "Make it mobile-friendly."
    call1 = _make_call1_output(
        [
            Call1CandidateItem(
                id=rejected_item_id,
                category=RequirementCategory.CONSTRAINT,
                summary="Timeline",
                status=PrimaryStatus.CONFIRMED,
                flags=[],
                evidence_candidate=EvidenceCandidate(
                    verbatim_phrase="Make It Mobile-Friendly",
                    surrounding_context="Make It Mobile-Friendly.",
                ),
            )
        ]
    )
    caplog.set_level(logging.WARNING, logger="briefready.verbatim_gate")
    results = verify_call1_evidence(
        raw_text,
        call1,
        request_id="unsafe request id with spaces",
    )

    assert results[0].evidence is None
    assert results[0].evidence_label == EvidenceLabel.SOURCE_MATCH_FAILED
    assert results[0].status == PrimaryStatus.UNCLEAR
    assert RequirementFlag.NEEDS_HUMAN_REVIEW in results[0].flags

    gate_logs = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "briefready.verbatim_gate"
    ]
    assert len(gate_logs) == 1
    assert gate_logs[0]["item_id"] == "redacted"
    assert gate_logs[0]["request_id"] == "redacted"
    assert gate_logs[0]["reason_codes"] == [
        REASON_PHRASE_NOT_FOUND_IN_SOURCE,
        REASON_CONTEXT_NOT_FOUND_IN_SOURCE,
    ]
    assert "unsafe request id with spaces" not in caplog.text
    if len(rejected_item_id) >= 3:
        assert rejected_item_id not in caplog.text


def test_sanitizer_helpers_keep_request_id_contract_and_strict_item_id_allowlist() -> None:
    """_sanitize_correlation_id keeps request correlation IDs while _sanitize_item_id redacts blank/invalid IDs."""
    from app.validators.verbatim_gate import _sanitize_correlation_id, _sanitize_item_id

    assert _sanitize_item_id("r1") == "r1"
    assert _sanitize_item_id("r2") == "r2"
    assert _sanitize_item_id("r123") == "r123"
    assert _sanitize_item_id(None) is None
    for blank_or_malformed in ("", "   ", " r1 ", "ArbitraryToken", "r0", "r12345"):
        assert _sanitize_item_id(blank_or_malformed) == "redacted"

    assert _sanitize_correlation_id("req_550e8400-e29b") == "req_550e8400-e29b"
    assert _sanitize_correlation_id(None) is None
    assert _sanitize_correlation_id("") is None
    assert _sanitize_correlation_id("   ") == "redacted"
    assert _sanitize_correlation_id("bad request id") == "redacted"
