"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Check, Copy, FileText, Pencil, RotateCcw, X } from "lucide-react";

import { StatusBadge } from "@/components/badges/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { formatBriefForClipboard } from "@/lib/copy/formatBriefForClipboard";
import {
  UNVERIFIED_BANNER_TEXT,
  type AnalyzeResponse,
  type BriefEntry,
  type ClientBriefEditState,
  type PrimaryStatus,
  type RequirementItem,
} from "@/types/api";

const FREELANCER_REVIEW_LABEL = "Freelancer-reviewed \u2014 client confirmation pending.";
const UNVERIFIED_MARKER_LABEL = "Unverified \u2014 pending semantic audit";
const TO_BE_CONFIRMED_MARKER_LABEL = "To be confirmed";

export interface EditableBriefPanelProps {
  result: AnalyzeResponse;
  editsByItemId: Record<string, ClientBriefEditState>;
  checklistCheckedByItemId: Record<string, boolean>;
  onUpdateEdit: (itemId: string, editedText: string) => void;
  onResetEdit?: (itemId: string) => void;
  disabled?: boolean;
}

interface BriefSectionConfig {
  id: string;
  title: string;
  description: string;
  entries: BriefEntry[];
  emptyMessage: string;
  fallbackStatus: PrimaryStatus;
  defaultMarker: string | null;
}

interface BriefEntryRowProps {
  entry: BriefEntry;
  item: RequirementItem | undefined;
  editState: ClientBriefEditState | undefined;
  fallbackStatus: PrimaryStatus;
  defaultMarker: string | null;
  disabled: boolean;
  onUpdateEdit: (itemId: string, editedText: string) => void;
  onResetEdit?: (itemId: string) => void;
}

function BriefEntryRow({
  entry,
  item,
  editState,
  fallbackStatus,
  defaultMarker,
  disabled,
  onUpdateEdit,
  onResetEdit,
}: BriefEntryRowProps) {
  const [isEditing, setIsEditing] = useState(false);
  const currentText = editState?.is_freelancer_edited ? editState.edited_text : entry.text;
  const [draftText, setDraftText] = useState(currentText);

  useEffect(() => {
    if (!isEditing) {
      setDraftText(currentText);
    }
  }, [currentText, isEditing]);

  const statusKind = item?.status ?? fallbackStatus;
  const markerLabel = entry.marker ?? defaultMarker;
  const isSaveDisabled = disabled || draftText.trim().length === 0;

  function handleStartEdit(): void {
    setDraftText(currentText);
    setIsEditing(true);
  }

  function handleCancelEdit(): void {
    setDraftText(currentText);
    setIsEditing(false);
  }

  function handleSaveEdit(): void {
    if (draftText.trim().length === 0) {
      return;
    }
    onUpdateEdit(entry.item_id, draftText);
    setIsEditing(false);
  }

  return (
    <li
      data-brief-item-id={entry.item_id}
      className="rounded-[10px] border border-[#E6E8EF] bg-white p-3.5 text-sm shadow-[0_1px_2px_rgba(23,25,35,0.02)]"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <StatusBadge kind={statusKind} />
          {item?.flags.map((flag) => (
            <StatusBadge key={flag} kind={flag} />
          ))}
          {markerLabel && (
            <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-medium text-[#667085]">
              {markerLabel}
            </Badge>
          )}
          {editState?.is_freelancer_edited && (
            <Badge className="whitespace-normal border border-[#B7791F]/40 bg-[#FFFBEB] text-left font-medium text-[#854D0E]">
              {editState.review_badge ?? FREELANCER_REVIEW_LABEL}
            </Badge>
          )}
        </div>

        {!isEditing && (
          <div className="flex shrink-0 items-center gap-1.5">
            {editState?.is_freelancer_edited && onResetEdit && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={disabled}
                onClick={() => onResetEdit(entry.item_id)}
                aria-label={`Revert edit for ${entry.item_id}`}
                className="text-xs text-[#667085] hover:text-[#171923]"
              >
                <RotateCcw className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={disabled}
              onClick={handleStartEdit}
              aria-label={`Edit entry ${entry.item_id}`}
            >
              <Pencil className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Edit
            </Button>
          </div>
        )}
      </div>

      {isEditing ? (
        <div className="mt-3 space-y-2.5 rounded-[10px] border border-[#E6E8EF] bg-[#F7F8FA] p-3">
          <label htmlFor={`brief-edit-${entry.item_id}`} className="sr-only">
            Edit brief entry {entry.item_id}
          </label>
          <Textarea
            id={`brief-edit-${entry.item_id}`}
            value={draftText}
            onChange={(event) => setDraftText(event.target.value)}
            rows={3}
            className="min-h-[84px] text-sm"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-[#667085]">
              Edits retain the AI classification and display &ldquo;{FREELANCER_REVIEW_LABEL}&rdquo;
            </span>
            <div className="flex items-center gap-2">
              <Button type="button" variant="outline" size="sm" onClick={handleCancelEdit}>
                <X className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                Cancel
              </Button>
              <Button type="button" size="sm" disabled={isSaveDisabled} onClick={handleSaveEdit}>
                <Check className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                Save
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <p className="mt-2.5 break-words [overflow-wrap:anywhere] leading-relaxed text-[#171923]">
          {currentText}
        </p>
      )}

      {entry.source_phrase && (
        <p className="mt-2 break-words [overflow-wrap:anywhere] text-xs text-[#667085]">
          Source quote: <span className="font-medium text-[#171923]">&ldquo;{entry.source_phrase}&rdquo;</span>
        </p>
      )}
    </li>
  );
}

/**
 * Document-style Draft Brief workspace rendering project overview, mutually exclusive
 * scope sections, local freelancer review edits, and safe clipboard export.
 */
export function EditableBriefPanel({
  result,
  editsByItemId,
  checklistCheckedByItemId,
  onUpdateEdit,
  onResetEdit,
  disabled = false,
}: EditableBriefPanelProps) {
  const [copyFeedback, setCopyFeedback] = useState<"idle" | "copied" | "error">("idle");
  const [manualCopyText, setManualCopyText] = useState<string | null>(null);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const itemsById = useMemo(() => {
    const map = new Map<string, RequirementItem>();
    for (const item of result.items) {
      map.set(item.id, item);
    }
    return map;
  }, [result.items]);

  const freelancerEdits = useMemo(
    () => Object.values(editsByItemId).filter((edit) => edit.is_freelancer_edited),
    [editsByItemId],
  );

  const sections: BriefSectionConfig[] = [
    {
      id: "confirmed-scope",
      title: "Confirmed Scope",
      description: "Verified requirements explicitly requested and backed by unique client quotes.",
      entries: result.brief.confirmed_entries,
      emptyMessage:
        result.audit_status === "unavailable"
          ? "Confirmed scope is empty while semantic audit is unavailable."
          : "No confirmed scope entries yet.",
      fallbackStatus: "Confirmed",
      defaultMarker: null,
    },
    {
      id: "unverified-scope",
      title: "Unverified / Pending Scope",
      description: "Extracted candidates awaiting Call 2 semantic audit verification.",
      entries: result.brief.unverified_entries,
      emptyMessage: "No unverified candidate entries.",
      fallbackStatus: "Unclear",
      defaultMarker: UNVERIFIED_MARKER_LABEL,
    },
    {
      id: "to-be-confirmed-scope",
      title: "Open Decisions (To Be Confirmed)",
      description: "Ambiguous, conflicting, human-review, or missing items requiring client clarification.",
      entries: result.brief.to_be_confirmed_entries,
      emptyMessage: "No open items to be confirmed.",
      fallbackStatus: "Missing",
      defaultMarker: TO_BE_CONFIRMED_MARKER_LABEL,
    },
  ];

  async function handleCopyBrief(): Promise<void> {
    if (copyTimerRef.current !== null) {
      clearTimeout(copyTimerRef.current);
      copyTimerRef.current = null;
    }

    const formatted = formatBriefForClipboard(result, editsByItemId, checklistCheckedByItemId);
    try {
      if (typeof navigator === "undefined" || !navigator.clipboard?.writeText) {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(formatted);
      setManualCopyText(null);
      setCopyFeedback("copied");
    } catch {
      setManualCopyText(formatted);
      setCopyFeedback("error");
    }

    copyTimerRef.current = setTimeout(() => {
      setCopyFeedback("idle");
      copyTimerRef.current = null;
    }, 3000);
  }

  const showUnverifiedBanner =
    result.audit_status === "unavailable" || result.brief.audit_status === "unavailable";

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 border-b border-[#E6E8EF]/70 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-[#5955D9]" aria-hidden="true" />
            <CardTitle className="text-base font-semibold text-[#171923]">Draft Brief</CardTitle>
          </div>
          <CardDescription className="text-xs text-[#667085] sm:text-sm">
            Documented scope boundaries for{" "}
            <span className="font-medium text-[#171923]">{result.project_type_detected}</span>.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {copyFeedback === "copied" && (
            <span role="status" className="text-xs font-medium text-[#16865B]">
              Copied to clipboard
            </span>
          )}
          {copyFeedback === "error" && (
            <span role="status" className="text-xs font-medium text-[#C24145]">
              Clipboard unavailable
            </span>
          )}
          <Button type="button" variant="outline" size="sm" onClick={() => void handleCopyBrief()}>
            <Copy className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            Copy Brief
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-6 pt-5">
        {manualCopyText !== null && (
          <div className="space-y-2 rounded-[10px] border border-[#E6E8EF] bg-[#F7F8FA] p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-[#171923]">
                Browser blocked clipboard write — select and copy manually:
              </p>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setManualCopyText(null)}
              >
                Dismiss
              </Button>
            </div>
            <Textarea
              readOnly
              value={manualCopyText}
              rows={6}
              aria-label="Formatted draft brief plain text"
              className="font-mono text-xs"
            />
          </div>
        )}

        <section
          aria-labelledby="brief-heading-project-overview"
          className="rounded-[12px] border border-[#E6E8EF] bg-[#F7F8FA] p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4
              id="brief-heading-project-overview"
              className="text-xs font-semibold uppercase tracking-wide text-[#667085]"
            >
              Project Overview
            </h4>
            <Badge
              className={
                result.audit_status === "verified"
                  ? "border border-[#16865B]/30 bg-[#ECFDF5] font-medium text-[#0F5C3E]"
                  : "border border-[#B7791F]/40 bg-[#FFFBEB] font-medium text-[#78350F]"
              }
            >
              {result.audit_status === "verified"
                ? "Audit verified"
                : "Unverified draft — audit unavailable"}
            </Badge>
          </div>
          <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
            <div>
              <dt className="text-[#667085]">Project type</dt>
              <dd className="mt-0.5 font-medium text-[#171923]">{result.project_type_detected}</dd>
            </div>
            <div>
              <dt className="text-[#667085]">Confirmed entries</dt>
              <dd className="mt-0.5 font-medium text-[#171923] tabular-nums">
                {result.brief.confirmed_entries.length}
              </dd>
            </div>
            <div>
              <dt className="text-[#667085]">Open / pending confirmation</dt>
              <dd className="mt-0.5 font-medium text-[#171923] tabular-nums">
                {result.brief.unverified_entries.length +
                  result.brief.to_be_confirmed_entries.length}
              </dd>
            </div>
          </dl>
        </section>

        {showUnverifiedBanner && (
          <Alert variant="warning" className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#B7791F]" aria-hidden="true" />
            <div className="space-y-0.5">
              <p className="font-semibold text-[#78350F]">
                {result.brief.banner ?? result.warning_banner ?? UNVERIFIED_BANNER_TEXT}
              </p>
              <p className="text-xs text-[#854D0E]">
                Candidate Confirmed items were downgraded to Unverified until Call 2 semantic audit
                completes.
              </p>
            </div>
          </Alert>
        )}

        {sections.map((section) => (
          <section
            key={section.id}
            aria-labelledby={`brief-heading-${section.id}`}
            className="space-y-2.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6E8EF] pb-2">
              <div>
                <h4
                  id={`brief-heading-${section.id}`}
                  className="text-sm font-semibold text-[#171923]"
                >
                  {section.title}
                </h4>
                <p className="text-xs text-[#667085]">{section.description}</p>
              </div>
              <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-medium tabular-nums text-[#171923]">
                {section.entries.length}
              </Badge>
            </div>

            {section.entries.length === 0 ? (
              <p className="rounded-[10px] border border-dashed border-[#E6E8EF] bg-[#F7F8FA] px-3.5 py-2.5 text-xs text-[#667085]">
                {section.emptyMessage}
              </p>
            ) : (
              <ul className="space-y-2.5">
                {section.entries.map((entry) => (
                  <BriefEntryRow
                    key={entry.item_id}
                    entry={entry}
                    item={itemsById.get(entry.item_id)}
                    editState={editsByItemId[entry.item_id]}
                    fallbackStatus={section.fallbackStatus}
                    defaultMarker={section.defaultMarker}
                    disabled={disabled}
                    onUpdateEdit={onUpdateEdit}
                    onResetEdit={onResetEdit}
                  />
                ))}
              </ul>
            )}
          </section>
        ))}

        {freelancerEdits.length > 0 && (
          <section
            aria-labelledby="brief-heading-freelancer-edits"
            className="space-y-2.5 rounded-[12px] border border-[#B7791F]/35 bg-[#FFFBEB]/60 p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4
                id="brief-heading-freelancer-edits"
                className="text-sm font-semibold text-[#78350F]"
              >
                Freelancer-Reviewed Edits
              </h4>
              <Badge className="border border-[#B7791F]/40 bg-white font-medium text-[#78350F] tabular-nums">
                {freelancerEdits.length} edited
              </Badge>
            </div>
            <p className="text-xs text-[#854D0E]">
              Local edits refine clarity for your client conversation and remain marked &ldquo;
              {FREELANCER_REVIEW_LABEL}&rdquo; — never treated as verified client approval.
            </p>
            <ul className="space-y-1.5 text-xs text-[#78350F]">
              {freelancerEdits.map((edit) => (
                <li
                  key={edit.item_id}
                  className="break-words [overflow-wrap:anywhere] rounded-[8px] border border-[#B7791F]/25 bg-white px-3 py-2"
                >
                  <span className="mr-1.5 font-mono text-[11px] font-semibold text-[#667085]">
                    [{edit.item_id}]
                  </span>
                  <span className="font-medium text-[#171923]">{edit.edited_text}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </CardContent>
    </Card>
  );
}
