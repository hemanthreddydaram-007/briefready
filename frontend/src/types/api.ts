/**
 * Frozen M0 API Contract Specification v2.0 (Clarifications 1 & 2 included).
 * Mirrors docs/api-contract.md and backend/app/schemas/*.
 */

export const MAX_INPUT_CODE_POINTS = 8000;
export const UNVERIFIED_BANNER_TEXT = "UNVERIFIED DRAFT \u2014 semantic audit unavailable";

export type PrimaryStatus = "Confirmed" | "Unclear" | "Missing";

export type RequirementFlag = "Conflict" | "Vagueness" | "Needs human review";

export type RequirementCategory =
  | "deliverable"
  | "constraint"
  | "timeline"
  | "integration"
  | "content_asset"
  | "acceptance"
  | "other";

export type ImpactDimension =
  | "scope"
  | "cost"
  | "dependency"
  | "risk"
  | "schedule"
  | "acceptance";

export type AuditStatus = "verified" | "unavailable";

export type AuditDisposition =
  | "not_applicable"
  | "passed"
  | "downgraded"
  | "unavailable";

export type ChecklistState = "confirmed" | "unverified" | "to_be_confirmed";

export type EvidenceLabel = "Not provided" | "Source match failed";

export type AuditFailureCode =
  | "LLM_RATE_LIMIT"
  | "LLM_TIMEOUT"
  | "LLM_UNAVAILABLE"
  | "LLM_INVALID_OUTPUT";

export type BriefEntryMarker =
  | "To be confirmed"
  | "Unverified \u2014 pending semantic audit";

export type ErrorCode =
  | "INPUT_EMPTY"
  | "INPUT_TOO_LARGE"
  | "REQUEST_BODY_TOO_LARGE"
  | "INVALID_JSON"
  | "VALIDATION_ERROR"
  | "INVALID_RETRY_SNAPSHOT"
  | "SNAPSHOT_EXPIRED"
  | "LLM_RATE_LIMIT"
  | "LLM_TIMEOUT"
  | "LLM_UNAVAILABLE"
  | "LLM_INVALID_OUTPUT"
  | "INTERNAL_ERROR";

export interface HealthResponse {
  status: "ok";
}

export interface ErrorDetail {
  code: ErrorCode;
  message: string;
  retryable: boolean;
  retry_after_seconds?: number | null;
  details?: Record<string, unknown>;
}

export interface ErrorResponse {
  request_id: string;
  error: ErrorDetail;
}

export interface EvidenceRef {
  verbatim_phrase: string;
  surrounding_context: string;
  occurrence_count: number;
  matched_by_context: boolean;
}

export interface PreAuditRequirementItem {
  id: string;
  category: RequirementCategory;
  summary: string;
  status: PrimaryStatus;
  flags: RequirementFlag[];
  conflict_id: string | null;
  conflict_summary: string | null;
  unresolved_reason: string | null;
  evidence: EvidenceRef | null;
  evidence_label: EvidenceLabel | null;
}

export interface RequirementItem extends PreAuditRequirementItem {
  audit_disposition: AuditDisposition;
  audit_note: string | null;
}

export interface SuggestionItem {
  id: string;
  related_item_id: string | null;
  label: "Suggestion \u2014 not client-confirmed";
  topic: string;
  options: string[];
  rationale: string;
}

export interface ClientQuestion {
  id: string;
  priority_rank: number;
  question: string;
  impact_areas: ImpactDimension[];
  related_item_ids: string[];
  is_conflict_question: boolean;
}

export interface BriefEntry {
  item_id: string;
  text: string;
  source_phrase: string | null;
  marker: BriefEntryMarker | null;
}

export interface ChecklistEntry {
  item_id: string;
  label: string;
  state: ChecklistState;
}

export interface DraftBrief {
  audit_status: AuditStatus;
  banner: typeof UNVERIFIED_BANNER_TEXT | null;
  confirmed_entries: BriefEntry[];
  unverified_entries: BriefEntry[];
  to_be_confirmed_entries: BriefEntry[];
  checklist: ChecklistEntry[];
}

export interface RetrySnapshot {
  schema_version: 1;
  request_id: string;
  raw_text_sha256: string;
  issued_at: string;
  expires_at: string;
  project_type_detected: string;
  pre_audit_candidate_items: PreAuditRequirementItem[];
  suggestions: SuggestionItem[];
  questions: ClientQuestion[];
  model_call1: string;
  call1_latency_ms: number;
}

export interface RetrySnapshotEnvelope {
  snapshot: RetrySnapshot;
  signature: string;
}

export interface AnalyzeMeta {
  model_call1: string;
  model_call2: string | null;
  latency_ms: number;
  call1_latency_ms: number;
  call2_latency_ms: number | null;
  audit_failure_code: AuditFailureCode | null;
  retry_after_seconds: number | null;
}

export interface AnalyzeResponse {
  request_id: string;
  project_type_detected: string;
  audit_status: AuditStatus;
  warning_banner: typeof UNVERIFIED_BANNER_TEXT | null;
  retry_audit_available: boolean;
  retry_snapshot: RetrySnapshotEnvelope | null;
  items: RequirementItem[];
  suggestions: SuggestionItem[];
  questions: ClientQuestion[];
  brief: DraftBrief;
  meta: AnalyzeMeta;
}

export interface ClientBriefEditState {
  item_id: string;
  original_status: PrimaryStatus;
  edited_text: string;
  is_freelancer_edited: boolean;
  review_badge: "Freelancer-reviewed \u2014 client confirmation pending." | null;
}
