"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Check, Copy, Pencil, X } from "lucide-react";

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
  disabled?: boolean;
}

interface BriefSectionConfig {
  id: string;
  title: string;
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
}

function BriefEntryRow({
  entry,
  item,
  editState,
  fallbackStatus,
  defaultMarker,
  disabled,
  onUpdateEdit,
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
      className="rounded-md border border-border bg-background p-3 text-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge kind={statusKind} />
          {item?.flags.map((flag) => (
            <StatusBadge key={flag} kind={flag} />
          ))}
          {markerLabel && (
            <Badge className="border border-border bg-muted font-medium text-foreground">
              {markerLabel}
            </Badge>
          )}
          {editState?.is_freelancer_edited && (
            <Badge className="border border-amber-700/40 bg-amber-50 font-medium text-amber-950">
              {editState.review_badge ?? FREELANCER_REVIEW_LABEL}
            </Badge>
          )}
        </div>

        {!isEditing && (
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
        )}
      </div>

      {isEditing ? (
        <div className="mt-3 space-y-2">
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
            <span className="text-xs text-muted-foreground">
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
        <p className="mt-2 leading-relaxed text-foreground">{currentText}</p>
      )}

      {entry.source_phrase && (
        <p className="mt-1.5 text-xs text-muted-foreground">
          Source evidence: <span className="font-medium">&ldquo;{entry.source_phrase}&rdquo;</span>
        </p>
      )}
    </li>
  );
}

/**
 * Renders the mutually exclusive Draft Brief sections with per-entry inline editing
 * and plain-text clipboard export.
 */
export function EditableBriefPanel({
  result,
  editsByItemId,
  checklistCheckedByItemId,
  onUpdateEdit,
  disabled = false,
}: EditableBriefPanelProps) {
  const [copyFeedback, setCopyFeedback] = useState<"idle" | "copied" | "error">("idle");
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

  const sections: BriefSectionConfig[] = [
    {
      id: "confirmed-scope",
      title: "Confirmed Scope",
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
      title: "Unverified (Pending Semantic Audit)",
      entries: result.brief.unverified_entries,
      emptyMessage: "No unverified candidate entries.",
      fallbackStatus: "Unclear",
      defaultMarker: UNVERIFIED_MARKER_LABEL,
    },
    {
      id: "to-be-confirmed-scope",
      title: "To Be Confirmed",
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
      setCopyFeedback("copied");
    } catch {
      setCopyFeedback("error");
    }

    copyTimerRef.current = setTimeout(() => {
      setCopyFeedback("idle");
      copyTimerRef.current = null;
    }, 2500);
  }

  const showUnverifiedBanner =
    result.audit_status === "unavailable" || result.brief.audit_status === "unavailable";

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <CardTitle>Draft Brief</CardTitle>
          <CardDescription>
            Project type: <span className="font-medium text-foreground">{result.project_type_detected}</span>
            {" · "}Mutually exclusive scope sections with inline freelancer edits.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {copyFeedback === "copied" && (
            <span role="status" className="text-xs font-medium text-emerald-800">
              Copied to clipboard
            </span>
          )}
          {copyFeedback === "error" && (
            <span role="status" className="text-xs font-medium text-destructive">
              Clipboard unavailable
            </span>
          )}
          <Button type="button" variant="outline" size="sm" onClick={() => void handleCopyBrief()}>
            <Copy className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            Copy Brief
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {showUnverifiedBanner && (
          <Alert variant="warning" className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div className="space-y-0.5">
              <p className="font-semibold">
                {result.brief.banner ?? result.warning_banner ?? UNVERIFIED_BANNER_TEXT}
              </p>
              <p className="text-xs text-amber-900/90">
                Candidate Confirmed items were downgraded to Unverified until Call 2 semantic audit
                completes.
              </p>
            </div>
          </Alert>
        )}

        {sections.map((section) => (
          <section key={section.id} aria-labelledby={`brief-heading-${section.id}`} className="space-y-2.5">
            <div className="flex items-center justify-between gap-2 border-b border-border pb-1.5">
              <h4 id={`brief-heading-${section.id}`} className="text-sm font-semibold text-foreground">
                {section.title}
              </h4>
              <Badge className="border border-border bg-muted font-medium text-muted-foreground">
                {section.entries.length}
              </Badge>
            </div>

            {section.entries.length === 0 ? (
              <p className="rounded-md border border-dashed border-border px-3 py-2.5 text-xs text-muted-foreground">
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
                  />
                ))}
              </ul>
            )}
          </section>
        ))}
      </CardContent>
    </Card>
  );
}
