"""Frozen M0 v2.0 Pydantic data contract models (Clarifications 1 & 2 included)."""

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional, Sequence
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_INPUT_CODE_POINTS = 8000
MAX_REQUIREMENT_ITEMS = 60
MAX_QUESTIONS = 30
MAX_SUGGESTIONS = 30
UNVERIFIED_BANNER_TEXT = "UNVERIFIED DRAFT \u2014 semantic audit unavailable"


class StrictBaseModel(BaseModel):
    """Base schema rejecting extra/unexpected fields across the M0 contract."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class PrimaryStatus(str, Enum):
    """Mutually exclusive primary statuses."""

    CONFIRMED = "Confirmed"
    UNCLEAR = "Unclear"
    MISSING = "Missing"


class RequirementFlag(str, Enum):
    """Additive flags (never primary statuses)."""

    CONFLICT = "Conflict"
    VAGUENESS = "Vagueness"
    NEEDS_HUMAN_REVIEW = "Needs human review"


class RequirementCategory(str, Enum):
    """Requirement categories."""

    DELIVERABLE = "deliverable"
    CONSTRAINT = "constraint"
    TIMELINE = "timeline"
    INTEGRATION = "integration"
    CONTENT_ASSET = "content_asset"
    ACCEPTANCE = "acceptance"
    OTHER = "other"


class ImpactDimension(str, Enum):
    """Question impact dimensions."""

    SCOPE = "scope"
    COST = "cost"
    DEPENDENCY = "dependency"
    RISK = "risk"
    SCHEDULE = "schedule"
    ACCEPTANCE = "acceptance"


class AuditStatus(str, Enum):
    """Semantic audit completion status."""

    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"


class AuditDisposition(str, Enum):
    """Per-item Call 2 disposition."""

    NOT_APPLICABLE = "not_applicable"
    PASSED = "passed"
    DOWNGRADED = "downgraded"
    UNAVAILABLE = "unavailable"


class ChecklistState(str, Enum):
    """Checklist item verification state."""

    CONFIRMED = "confirmed"
    UNVERIFIED = "unverified"
    TO_BE_CONFIRMED = "to_be_confirmed"


class EvidenceLabel(str, Enum):
    """Explicit labels distinguishing missing evidence from failed matches."""

    NOT_PROVIDED = "Not provided"
    SOURCE_MATCH_FAILED = "Source match failed"


class AuditFailureCode(str, Enum):
    """Call 2 failure classifications."""

    LLM_RATE_LIMIT = "LLM_RATE_LIMIT"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    LLM_INVALID_OUTPUT = "LLM_INVALID_OUTPUT"


class BriefEntryMarker(str, Enum):
    """Markers attached to unconfirmed brief entries."""

    TO_BE_CONFIRMED = "To be confirmed"
    UNVERIFIED_PENDING_AUDIT = "Unverified \u2014 pending semantic audit"


class Call2Decision(str, Enum):
    """Downgrade-only semantic audit decisions allowed for Gemini Call 2."""

    PASS = "PASS"
    DOWNGRADE = "DOWNGRADE"


class HealthResponse(StrictBaseModel):
    """Minimal stateless health-check response."""

    status: Literal["ok"] = "ok"


class AnalyzeRequest(StrictBaseModel):
    """Request body for POST /api/analyze."""

    raw_text: str

    @model_validator(mode="after")
    def validate_raw_text_bounds(self) -> "AnalyzeRequest":
        if len(self.raw_text.strip()) == 0:
            raise ValueError("raw_text must contain at least 1 non-whitespace character.")
        if len(self.raw_text) > MAX_INPUT_CODE_POINTS:
            raise ValueError(f"raw_text must not exceed {MAX_INPUT_CODE_POINTS} Unicode code points.")
        return self


class EvidenceCandidate(StrictBaseModel):
    """Gemini Call 1 evidence candidate ONLY (no offsets or matching booleans)."""

    verbatim_phrase: str = Field(min_length=1)
    surrounding_context: str = Field(min_length=1)


class EvidenceRef(StrictBaseModel):
    """Python-verified evidence reference (zero backend character offsets)."""

    verbatim_phrase: str = Field(min_length=1)
    surrounding_context: str = Field(min_length=1)
    occurrence_count: int = Field(ge=1)
    matched_by_context: bool


def _validate_conflict_fields(
    status: PrimaryStatus,
    flags: list[RequirementFlag],
    conflict_id: Optional[str],
    conflict_summary: Optional[str],
) -> None:
    """Validate Conflict flag consistency with status and conflict metadata."""
    has_conflict = RequirementFlag.CONFLICT in flags
    if has_conflict:
        if status != PrimaryStatus.UNCLEAR:
            raise ValueError("Conflicting item must have primary status Unclear.")
        if not conflict_id or not conflict_id.strip():
            raise ValueError("Conflicting item requires non-empty conflict_id.")
        if not conflict_summary or not conflict_summary.strip():
            raise ValueError("Conflicting item requires non-empty conflict_summary.")
    elif conflict_id is not None or conflict_summary is not None:
        raise ValueError("conflict_id and conflict_summary must be null when Conflict flag is absent.")


def _validate_core_item_invariants(
    item_id: str,
    status: PrimaryStatus,
    flags: list[RequirementFlag],
    conflict_id: Optional[str],
    conflict_summary: Optional[str],
    unresolved_reason: Optional[str],
    evidence: Optional[EvidenceRef],
    evidence_label: Optional[EvidenceLabel],
) -> None:
    """Validate shared status, conflict, and evidence invariants."""
    if item_id.strip() == "":
        raise ValueError("Requirement item id must be non-empty.")
    if len(set(flags)) != len(flags):
        raise ValueError("flags must not contain duplicate values.")

    _validate_conflict_fields(status, flags, conflict_id, conflict_summary)

    if status == PrimaryStatus.CONFIRMED:
        if unresolved_reason is not None:
            raise ValueError("Confirmed item must have unresolved_reason=null.")
        if evidence is None or not evidence.matched_by_context or evidence_label is not None:
            raise ValueError("Confirmed item requires uniquely matched evidence and evidence_label=null.")
    elif status == PrimaryStatus.MISSING:
        if not unresolved_reason or not unresolved_reason.strip():
            raise ValueError("Missing item requires non-empty unresolved_reason.")
        if evidence is not None or evidence_label != EvidenceLabel.NOT_PROVIDED:
            raise ValueError("Missing item must have evidence=null and evidence_label='Not provided'.")
    else:  # PrimaryStatus.UNCLEAR
        if not unresolved_reason or not unresolved_reason.strip():
            raise ValueError("Unclear item requires non-empty unresolved_reason.")
        if evidence is None:
            if evidence_label != EvidenceLabel.SOURCE_MATCH_FAILED or RequirementFlag.NEEDS_HUMAN_REVIEW not in flags:
                raise ValueError(
                    "Unclear item with null evidence must have evidence_label='Source match failed' "
                    "and Needs human review flag."
                )
        else:
            if evidence_label is not None:
                raise ValueError("Unclear item with populated evidence must have evidence_label=null.")
            if not evidence.matched_by_context and RequirementFlag.NEEDS_HUMAN_REVIEW not in flags:
                raise ValueError(
                    "Ambiguous context (matched_by_context=false) requires Needs human review flag."
                )


class Call1CandidateItem(StrictBaseModel):
    """Gemini Call 1 extracted candidate requirement before Python evidence verification."""

    id: str = Field(min_length=1)
    category: RequirementCategory
    summary: str = Field(min_length=1)
    status: PrimaryStatus
    flags: list[RequirementFlag] = Field(default_factory=list)
    conflict_id: Optional[str] = None
    conflict_summary: Optional[str] = None
    unresolved_reason: Optional[str] = None
    evidence_candidate: Optional[EvidenceCandidate] = None

    @model_validator(mode="after")
    def validate_candidate_invariants(self) -> "Call1CandidateItem":
        if self.id.strip() == "":
            raise ValueError("Requirement item id must be non-empty.")
        if self.summary.strip() == "":
            raise ValueError("Requirement item summary must be non-empty.")
        if len(set(self.flags)) != len(self.flags):
            raise ValueError("flags must not contain duplicate values.")

        _validate_conflict_fields(self.status, self.flags, self.conflict_id, self.conflict_summary)

        if self.status == PrimaryStatus.CONFIRMED:
            if self.unresolved_reason is not None:
                raise ValueError("Confirmed item must have unresolved_reason=null.")
            if self.evidence_candidate is None:
                raise ValueError("Confirmed item requires evidence_candidate.")
        elif self.status == PrimaryStatus.MISSING:
            if not self.unresolved_reason or not self.unresolved_reason.strip():
                raise ValueError("Missing item requires non-empty unresolved_reason.")
            if self.evidence_candidate is not None:
                raise ValueError("Missing item must have evidence_candidate=null.")
        else:  # PrimaryStatus.UNCLEAR
            if not self.unresolved_reason or not self.unresolved_reason.strip():
                raise ValueError("Unclear item requires non-empty unresolved_reason.")
            if self.evidence_candidate is None:
                raise ValueError("Unclear item requires evidence_candidate.")
        return self


def _validate_item_question_cross_references(
    items: Sequence[Any],
    suggestions: Sequence[Any],
    questions: Sequence[Any],
) -> set[str]:
    """Validate unique IDs, question ranks, item links, and conflict-group consistency."""
    item_ids = [item.id for item in items]
    if len(item_ids) != len(set(item_ids)):
        raise ValueError("Requirement item IDs must be unique.")
    item_id_set = set(item_ids)

    sug_ids = [sug.id for sug in suggestions]
    if len(sug_ids) != len(set(sug_ids)):
        raise ValueError("Suggestion IDs must be unique.")
    for sug in suggestions:
        if sug.related_item_id is not None and sug.related_item_id not in item_id_set:
            raise ValueError(f"Suggestion {sug.id} references unknown item {sug.related_item_id}.")

    q_ids = [q.id for q in questions]
    if len(q_ids) != len(set(q_ids)):
        raise ValueError("Question IDs must be unique.")
    ranks = [q.priority_rank for q in questions]
    if ranks != list(range(1, len(ranks) + 1)):
        raise ValueError("Question priority_rank must be sequential starting from 1.")
    for q in questions:
        if not set(q.related_item_ids).issubset(item_id_set):
            raise ValueError(f"Question {q.id} references unknown requirement item IDs.")

    conflict_groups: dict[str, list[Any]] = {}
    conflict_item_ids: set[str] = set()
    for item in items:
        if item.conflict_id is not None:
            conflict_groups.setdefault(item.conflict_id, []).append(item)
            conflict_item_ids.add(item.id)
    for cid, members in conflict_groups.items():
        if len(members) < 2:
            raise ValueError(f"Conflict group {cid} must contain at least 2 items.")
        summaries = {member.conflict_summary for member in members}
        if len(summaries) != 1:
            raise ValueError(f"Conflict group {cid} members must share identical conflict_summary.")
    for q in questions:
        if q.is_conflict_question and not (set(q.related_item_ids) & conflict_item_ids):
            raise ValueError(f"Conflict question {q.id} must reference an actual conflict group.")

    return item_id_set


class PreAuditRequirementItem(StrictBaseModel):
    """Python-validated pre-Call-2 item stored in RetrySnapshot (Clarification 1)."""

    id: str = Field(min_length=1)
    category: RequirementCategory
    summary: str = Field(min_length=1)
    status: PrimaryStatus
    flags: list[RequirementFlag] = Field(default_factory=list)
    conflict_id: Optional[str] = None
    conflict_summary: Optional[str] = None
    unresolved_reason: Optional[str] = None
    evidence: Optional[EvidenceRef] = None
    evidence_label: Optional[EvidenceLabel] = None

    @model_validator(mode="after")
    def validate_invariants(self) -> "PreAuditRequirementItem":
        _validate_core_item_invariants(
            self.id,
            self.status,
            self.flags,
            self.conflict_id,
            self.conflict_summary,
            self.unresolved_reason,
            self.evidence,
            self.evidence_label,
        )
        return self


class RequirementItem(StrictBaseModel):
    """Final requirement item returned in AnalyzeResponse."""

    id: str = Field(min_length=1)
    category: RequirementCategory
    summary: str = Field(min_length=1)
    status: PrimaryStatus
    flags: list[RequirementFlag] = Field(default_factory=list)
    conflict_id: Optional[str] = None
    conflict_summary: Optional[str] = None
    unresolved_reason: Optional[str] = None
    evidence: Optional[EvidenceRef] = None
    evidence_label: Optional[EvidenceLabel] = None
    audit_disposition: AuditDisposition
    audit_note: Optional[str] = None

    @model_validator(mode="after")
    def validate_invariants(self) -> "RequirementItem":
        _validate_core_item_invariants(
            self.id,
            self.status,
            self.flags,
            self.conflict_id,
            self.conflict_summary,
            self.unresolved_reason,
            self.evidence,
            self.evidence_label,
        )
        return self


class SuggestionItem(StrictBaseModel):
    """Advisory implementation option kept strictly outside confirmed scope."""

    id: str = Field(min_length=1)
    related_item_id: Optional[str] = None
    label: Literal["Suggestion \u2014 not client-confirmed"] = "Suggestion \u2014 not client-confirmed"
    topic: str = Field(min_length=1)
    options: list[str] = Field(min_length=1)
    rationale: str = Field(min_length=1)


class ClientQuestion(StrictBaseModel):
    """Prioritized plain-language client question."""

    id: str = Field(min_length=1)
    priority_rank: int = Field(ge=1)
    question: str = Field(min_length=1)
    impact_areas: list[ImpactDimension] = Field(min_length=1)
    related_item_ids: list[str] = Field(min_length=1)
    is_conflict_question: bool

    @model_validator(mode="after")
    def validate_question(self) -> "ClientQuestion":
        if len(set(self.related_item_ids)) != len(self.related_item_ids):
            raise ValueError("related_item_ids must not contain duplicates.")
        return self


class Call1Output(StrictBaseModel):
    """Structured output contract expected from Gemini Call 1."""

    project_type_detected: str = Field(min_length=1)
    candidate_items: list[Call1CandidateItem] = Field(min_length=1, max_length=MAX_REQUIREMENT_ITEMS)
    suggestions: list[SuggestionItem] = Field(default_factory=list, max_length=MAX_SUGGESTIONS)
    questions: list[ClientQuestion] = Field(default_factory=list, max_length=MAX_QUESTIONS)

    @model_validator(mode="after")
    def validate_call1_cross_references(self) -> "Call1Output":
        if self.project_type_detected.strip() == "":
            raise ValueError("project_type_detected must be non-empty.")
        _validate_item_question_cross_references(
            self.candidate_items,
            self.suggestions,
            self.questions,
        )
        return self


class Call2ConflictPair(StrictBaseModel):
    """Contradicting requirement group detected or confirmed by Gemini Call 2."""

    item_ids: list[str] = Field(min_length=2)
    conflict_id: str = Field(min_length=1)
    conflict_summary: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_conflict_pair(self) -> "Call2ConflictPair":
        if self.conflict_id.strip() == "":
            raise ValueError("conflict_id must be non-empty.")
        if self.conflict_summary.strip() == "":
            raise ValueError("conflict_summary must be non-empty.")
        if any(item_id.strip() == "" for item_id in self.item_ids):
            raise ValueError("conflict_pairs item_ids must be non-empty.")
        if len(set(self.item_ids)) != len(self.item_ids):
            raise ValueError("conflict_pairs item_ids must be unique within a pair.")
        return self


class Call2ItemAudit(StrictBaseModel):
    """Per-item semantic audit verdict produced by Gemini Call 2."""

    item_id: str = Field(min_length=1)
    decision: Call2Decision
    reason: str = Field(min_length=1, max_length=500)
    conflict_id: Optional[str] = None

    @model_validator(mode="after")
    def validate_item_audit(self) -> "Call2ItemAudit":
        if self.item_id.strip() == "":
            raise ValueError("audit item_id must be non-empty.")
        stripped_reason = self.reason.strip()
        if not stripped_reason:
            raise ValueError("audit reason must be non-empty.")
        self.reason = stripped_reason
        if self.conflict_id is not None:
            if self.conflict_id.strip() == "":
                raise ValueError("audit conflict_id must be non-empty when provided.")
            if self.decision != Call2Decision.DOWNGRADE:
                raise ValueError("audit with conflict_id must use decision DOWNGRADE.")
        return self


class Call2AuditOutput(StrictBaseModel):
    """Structured output contract expected from Gemini Call 2."""

    audits: list[Call2ItemAudit] = Field(default_factory=list)
    conflict_pairs: list[Call2ConflictPair] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_audit_output(self) -> "Call2AuditOutput":
        audit_ids = [audit.item_id for audit in self.audits]
        if len(audit_ids) != len(set(audit_ids)):
            raise ValueError("Call2AuditOutput audits must not contain duplicate item_id values.")

        pair_ids = [pair.conflict_id for pair in self.conflict_pairs]
        if len(pair_ids) != len(set(pair_ids)):
            raise ValueError("Call2AuditOutput conflict_pairs must have unique conflict_id values.")

        pairs_by_id = {pair.conflict_id: pair for pair in self.conflict_pairs}
        for audit in self.audits:
            if audit.conflict_id is not None:
                pair = pairs_by_id.get(audit.conflict_id)
                if pair is None or audit.item_id not in pair.item_ids:
                    raise ValueError(
                        f"Audit for {audit.item_id} references unknown or mismatched conflict_id {audit.conflict_id}."
                    )
        return self


class BriefEntry(StrictBaseModel):
    """Single line item within a mutually exclusive brief partition."""

    item_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source_phrase: Optional[str] = None
    marker: Optional[BriefEntryMarker] = None


class ChecklistEntry(StrictBaseModel):
    """Checklist entry mapped 1-to-1 with extracted requirement items."""

    item_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    state: ChecklistState


class DraftBrief(StrictBaseModel):
    """Mutually exclusive brief partitions and 1-to-1 checklist."""

    audit_status: AuditStatus
    banner: Optional[Literal["UNVERIFIED DRAFT \u2014 semantic audit unavailable"]] = None
    confirmed_entries: list[BriefEntry]
    unverified_entries: list[BriefEntry]
    to_be_confirmed_entries: list[BriefEntry]
    checklist: list[ChecklistEntry]

    @model_validator(mode="after")
    def validate_brief(self) -> "DraftBrief":
        c_ids = [entry.item_id for entry in self.confirmed_entries]
        u_ids = [entry.item_id for entry in self.unverified_entries]
        t_ids = [entry.item_id for entry in self.to_be_confirmed_entries]
        if len(c_ids) != len(set(c_ids)) or len(u_ids) != len(set(u_ids)) or len(t_ids) != len(set(t_ids)):
            raise ValueError("Duplicate item_id within brief collection.")
        if (set(c_ids) & set(u_ids)) or (set(c_ids) & set(t_ids)) or (set(u_ids) & set(t_ids)):
            raise ValueError("Brief collections must be mutually exclusive.")
        if self.audit_status == AuditStatus.UNAVAILABLE:
            if self.banner != UNVERIFIED_BANNER_TEXT or len(self.confirmed_entries) != 0:
                raise ValueError("Unavailable audit brief requires outage banner and empty confirmed_entries.")
            if any(entry.state == ChecklistState.CONFIRMED for entry in self.checklist):
                raise ValueError("Unavailable audit checklist cannot mark items confirmed.")
        else:
            if self.banner is not None or len(self.unverified_entries) != 0:
                raise ValueError("Verified audit brief must have banner=null and empty unverified_entries.")
        return self


class RetrySnapshot(StrictBaseModel):
    """Signed pre-Call-2 candidate state snapshot."""

    schema_version: Literal[1] = 1
    request_id: str = Field(min_length=1)
    raw_text_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    issued_at: datetime
    expires_at: datetime
    project_type_detected: str = Field(min_length=1)
    pre_audit_candidate_items: list[PreAuditRequirementItem] = Field(min_length=1, max_length=MAX_REQUIREMENT_ITEMS)
    suggestions: list[SuggestionItem] = Field(max_length=MAX_SUGGESTIONS)
    questions: list[ClientQuestion] = Field(max_length=MAX_QUESTIONS)
    model_call1: str = Field(min_length=1)
    call1_latency_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_timestamps(self) -> "RetrySnapshot":
        if self.issued_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("Snapshot timestamps must be timezone-aware UTC datetimes.")
        if self.expires_at <= self.issued_at:
            raise ValueError("expires_at must be later than issued_at.")
        return self


class RetrySnapshotEnvelope(StrictBaseModel):
    """Signed retry snapshot envelope returned to and from browser."""

    snapshot: RetrySnapshot
    signature: str = Field(pattern=r"^[a-f0-9]{64}$")


class RetryAuditRequest(StrictBaseModel):
    """Request body for POST /api/analyze/retry-audit."""

    raw_text: str
    retry_snapshot: RetrySnapshotEnvelope

    @model_validator(mode="after")
    def validate_raw_text_bounds(self) -> "RetryAuditRequest":
        if len(self.raw_text.strip()) == 0:
            raise ValueError("raw_text must contain at least 1 non-whitespace character.")
        if len(self.raw_text) > MAX_INPUT_CODE_POINTS:
            raise ValueError(f"raw_text must not exceed {MAX_INPUT_CODE_POINTS} Unicode code points.")
        return self


class AnalyzeMeta(StrictBaseModel):
    """Telemetry metadata for analysis and audit calls."""

    model_call1: str = Field(min_length=1)
    model_call2: Optional[str] = None
    latency_ms: int = Field(ge=0)
    call1_latency_ms: int = Field(ge=0)
    call2_latency_ms: Optional[int] = Field(default=None, ge=0)
    audit_failure_code: Optional[AuditFailureCode] = None
    retry_after_seconds: Optional[int] = Field(default=None, ge=0)


class AnalyzeResponse(StrictBaseModel):
    """Unified response returned by POST /api/analyze and POST /api/analyze/retry-audit."""

    request_id: str = Field(min_length=1)
    project_type_detected: str = Field(min_length=1)
    audit_status: AuditStatus
    warning_banner: Optional[Literal["UNVERIFIED DRAFT \u2014 semantic audit unavailable"]] = None
    retry_audit_available: bool
    retry_snapshot: Optional[RetrySnapshotEnvelope] = None
    items: list[RequirementItem] = Field(min_length=1, max_length=MAX_REQUIREMENT_ITEMS)
    suggestions: list[SuggestionItem] = Field(max_length=MAX_SUGGESTIONS)
    questions: list[ClientQuestion] = Field(max_length=MAX_QUESTIONS)
    brief: DraftBrief
    meta: AnalyzeMeta

    @model_validator(mode="after")
    def validate_cross_references(self) -> "AnalyzeResponse":
        item_id_set = _validate_item_question_cross_references(
            self.items,
            self.suggestions,
            self.questions,
        )

        brief_ids = (
            {entry.item_id for entry in self.brief.confirmed_entries}
            | {entry.item_id for entry in self.brief.unverified_entries}
            | {entry.item_id for entry in self.brief.to_be_confirmed_entries}
        )
        if brief_ids != item_id_set:
            raise ValueError("Brief collections must partition all requirement items 1-to-1.")
        checklist_map = {entry.item_id: entry.state for entry in self.brief.checklist}
        if len(checklist_map) != len(self.brief.checklist) or set(checklist_map.keys()) != item_id_set:
            raise ValueError("Checklist must cover all requirement items 1-to-1.")
        for item in self.items:
            expected_state = (
                ChecklistState.CONFIRMED
                if item.status == PrimaryStatus.CONFIRMED
                else (
                    ChecklistState.UNVERIFIED
                    if item.audit_disposition == AuditDisposition.UNAVAILABLE
                    else ChecklistState.TO_BE_CONFIRMED
                )
            )
            if checklist_map[item.id] != expected_state:
                raise ValueError(
                    f"Checklist state for {item.id} must be {expected_state.value}, got {checklist_map[item.id].value}."
                )

        if self.audit_status == AuditStatus.UNAVAILABLE:
            if not self.retry_audit_available or self.retry_snapshot is None or self.warning_banner != UNVERIFIED_BANNER_TEXT:
                raise ValueError("Unavailable audit response requires banner, retry_audit_available=True, and retry_snapshot.")
        else:
            if self.retry_audit_available or self.retry_snapshot is not None or self.warning_banner is not None:
                raise ValueError("Verified audit response cannot carry warning_banner or retry_snapshot.")
        return self
