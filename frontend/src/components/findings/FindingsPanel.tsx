"use client";

import { useMemo, useState } from "react";
import { AlertCircle, Check, Pencil, RotateCcw, ShieldAlert, X } from "lucide-react";
import { StatusBadge } from "@/components/badges/StatusBadge";
import { QuoteCardList } from "@/components/evidence/QuoteCardList";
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
import { FREELANCER_REVIEW_LABEL, getEffectiveItemText } from "@/lib/copy/formatBriefForClipboard";
import { cn } from "@/lib/utils";
import type {
  AuditDisposition,
  ClientBriefEditState,
  PrimaryStatus,
  RequirementCategory,
  RequirementItem,
} from "@/types/api";

export interface FindingsPanelProps {
  items: RequirementItem[];
  projectTypeDetected?: string;
  rawText?: string;
  editsByItemId?: Record<string, ClientBriefEditState>;
  onUpdateEdit?: (itemId: string, editedText: string) => void;
  onResetEdit?: (itemId: string) => void;
  editsDisabled?: boolean;
}

type FindingsFilter = "all" | "Confirmed" | "Unclear" | "Missing" | "Conflict" | "Needs human review";

interface StatusSectionSpec {
  status: PrimaryStatus;
  description: string;
  emptyText: string;
}

const PRIMARY_STATUS_SECTIONS: readonly StatusSectionSpec[] = [
  {
    status: "Confirmed",
    description:
      "Explicitly requested requirements backed by verified client quotes (independent flags such as Vagueness may still apply).",
    emptyText: "No requirements are currently Confirmed.",
  },
  {
    status: "Unclear",
    description:
      "Ambiguous, conflicting, failed-quote, or pending-audit requirements needing clarification or human review.",
    emptyText: "No Unclear items detected.",
  },
  {
    status: "Missing",
    description:
      "Project-relevant decisions or details omitted from the client request (no source quotes invented).",
    emptyText: "No Missing items detected.",
  },
];

const CATEGORY_LABELS: Record<RequirementCategory, string> = {
  deliverable: "Deliverable",
  constraint: "Constraint",
  timeline: "Timeline",
  integration: "Integration",
  content_asset: "Content / Asset",
  acceptance: "Acceptance",
  other: "Other",
};

const DISPOSITION_LABELS: Record<AuditDisposition, string> = {
  passed: "Audit passed",
  downgraded: "Audit downgraded",
  unavailable: "Audit unavailable",
  not_applicable: "Pre-audit status",
};

function groupItemsByPrimaryStatus(
  items: RequirementItem[],
): Record<PrimaryStatus, RequirementItem[]> {
  const grouped: Record<PrimaryStatus, RequirementItem[]> = {
    Confirmed: [],
    Unclear: [],
    Missing: [],
  };

  for (const item of items) {
    grouped[item.status].push(item);
  }

  return grouped;
}

function RequirementItemCard({
  item,
  rawText,
  editState,
  onUpdateEdit,
  onResetEdit,
  editsDisabled = false,
}: {
  item: RequirementItem;
  rawText?: string;
  editState?: ClientBriefEditState;
  onUpdateEdit?: (itemId: string, editedText: string) => void;
  onResetEdit?: (itemId: string) => void;
  editsDisabled?: boolean;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const currentSummary = getEffectiveItemText(item.summary, editState);
  const [draftSummary, setDraftSummary] = useState(currentSummary);

  const hasConflictInfo =
    item.flags.includes("Conflict") ||
    item.conflict_id !== null ||
    item.conflict_summary !== null;

  const isSaveDisabled = editsDisabled || draftSummary.trim().length === 0;

  function handleStartEdit() {
    setDraftSummary(currentSummary);
    setIsEditing(true);
  }

  function handleCancelEdit() {
    setDraftSummary(currentSummary);
    setIsEditing(false);
  }

  function handleSaveEdit() {
    if (!onUpdateEdit || draftSummary.trim().length === 0) {
      return;
    }
    onUpdateEdit(item.id, draftSummary);
    setIsEditing(false);
  }

  return (
    <article
      data-item-id={item.id}
      className="min-w-0 space-y-3 rounded-[12px] border border-[#E6E8EF] bg-white p-4 shadow-[0_1px_2px_rgba(23,25,35,0.03)]"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <StatusBadge kind={item.status} />
          {item.flags.map((flag) => (
            <StatusBadge key={flag} kind={flag} />
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-medium text-[#171923]">
            {CATEGORY_LABELS[item.category]}
          </Badge>
          <Badge className="border border-[#E6E8EF] bg-white font-mono text-[11px] text-[#667085]">
            {item.id}
          </Badge>
          {editState?.is_freelancer_edited && onResetEdit && !isEditing && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={editsDisabled}
              onClick={() => onResetEdit(item.id)}
              aria-label={`Revert edit for ${item.id}`}
              className="min-h-[32px] px-2 text-xs text-[#667085] hover:text-[#171923]"
            >
              <RotateCcw className="mr-1 h-3 w-3" aria-hidden="true" />
              Reset
            </Button>
          )}
          {onUpdateEdit && !isEditing && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={editsDisabled}
              onClick={handleStartEdit}
              aria-label={`Edit requirement ${item.id}`}
              className="min-h-[32px] px-2 text-xs text-[#667085] hover:text-[#171923]"
            >
              <Pencil className="mr-1 h-3 w-3" aria-hidden="true" />
              Edit
            </Button>
          )}
        </div>
      </div>

      {isEditing ? (
        <div className="space-y-2 rounded-[10px] border border-[#E6E8EF] bg-[#F7F8FA] p-3">
          <label htmlFor={`req-edit-${item.id}`} className="sr-only">
            Edit requirement {item.id} summary
          </label>
          <Textarea
            id={`req-edit-${item.id}`}
            value={draftSummary}
            onChange={(event) => setDraftSummary(event.target.value)}
            rows={2}
            className="min-h-[76px] text-sm"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-[#667085]">
              {FREELANCER_REVIEW_LABEL}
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
        <div className="space-y-1.5">
          <p className="break-words [overflow-wrap:anywhere] text-sm font-medium leading-snug text-[#171923]">
            {currentSummary}
          </p>
          {editState?.is_freelancer_edited && (
            <Badge className="whitespace-normal border border-[#B7791F]/40 bg-[#FFFBEB] text-left font-medium text-[#854D0E]">
              {editState.review_badge ?? FREELANCER_REVIEW_LABEL}
            </Badge>
          )}
        </div>
      )}

      {hasConflictInfo && (
        <div
          role="note"
          className="flex items-start gap-2 rounded-[10px] border border-[#C24145]/30 bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#C24145]" aria-hidden="true" />
          <div className="min-w-0 space-y-0.5">
            <p className="font-semibold">
              Conflict{item.conflict_id ? ` (${item.conflict_id})` : ""}
            </p>
            {item.conflict_summary && <p className="leading-relaxed">{item.conflict_summary}</p>}
          </div>
        </div>
      )}

      {(item.unresolved_reason || item.audit_note) && (
        <div className="space-y-1.5 border-t border-[#E6E8EF]/80 pt-2.5">
          <p className="text-[11px] font-medium uppercase tracking-wide text-[#667085]">
            AI Classification &amp; Audit Notes
          </p>

          {item.unresolved_reason && (
            <div className="rounded-[8px] border border-[#E6E8EF] bg-[#F7F8FA] px-3 py-2 text-xs text-[#171923]">
              <span className="font-semibold">Unresolved reason: </span>
              <span className="text-[#667085]">{item.unresolved_reason}</span>
            </div>
          )}

          {item.audit_note && (
            <div className="flex items-start gap-2 rounded-[8px] border border-[#B7791F]/30 bg-[#FFFBEB]/70 px-3 py-2 text-xs text-[#78350F]">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#B7791F]" aria-hidden="true" />
              <div className="min-w-0">
                <span className="font-semibold">
                  Semantic audit ({DISPOSITION_LABELS[item.audit_disposition]}):{" "}
                </span>
                <span>{item.audit_note}</span>
              </div>
            </div>
          )}
        </div>
      )}

      <QuoteCardList
        evidence={item.evidence}
        evidenceLabel={item.evidence_label}
        rawText={rawText}
      />
    </article>
  );
}

/**
 * Displays extracted requirement findings grouped across Confirmed, Unclear, and Missing,
 * with filter chips, verbatim source quotes cleanly separated from AI notes, and optional inline editing.
 */
export function FindingsPanel({
  items,
  projectTypeDetected,
  rawText,
  editsByItemId,
  onUpdateEdit,
  onResetEdit,
  editsDisabled = false,
}: FindingsPanelProps) {
  const [filter, setFilter] = useState<FindingsFilter>("all");

  const filteredItems = useMemo(() => {
    if (filter === "all") {
      return items;
    }
    if (filter === "Confirmed" || filter === "Unclear" || filter === "Missing") {
      return items.filter((item) => item.status === filter);
    }
    return items.filter((item) => item.flags.includes(filter));
  }, [filter, items]);

  const grouped = groupItemsByPrimaryStatus(filteredItems);

  const filterOptions: { key: FindingsFilter; label: string; count: number }[] = [
    { key: "all", label: "All", count: items.length },
    { key: "Confirmed", label: "Confirmed", count: items.filter((i) => i.status === "Confirmed").length },
    { key: "Unclear", label: "Unclear", count: items.filter((i) => i.status === "Unclear").length },
    { key: "Missing", label: "Missing", count: items.filter((i) => i.status === "Missing").length },
    { key: "Conflict", label: "Conflicts", count: items.filter((i) => i.flags.includes("Conflict")).length },
    {
      key: "Needs human review",
      label: "Needs review",
      count: items.filter((i) => i.flags.includes("Needs human review")).length,
    },
  ];

  const visibleSections = PRIMARY_STATUS_SECTIONS.filter((section) => {
    if (filter === "Confirmed" || filter === "Unclear" || filter === "Missing") {
      return section.status === filter;
    }
    return true;
  });

  return (
    <Card>
      <CardHeader className="space-y-4 border-b border-[#E6E8EF]/70 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-1">
            <CardTitle className="text-base font-semibold text-[#171923]">
              Extracted Requirement Findings
            </CardTitle>
            <CardDescription className="text-xs text-[#667085] sm:text-sm">
              Grouped under Confirmed, Unclear, and Missing with independent flags and verbatim
              source verification.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {projectTypeDetected && (
              <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-medium text-[#171923]">
                Project type: {projectTypeDetected}
              </Badge>
            )}
            <Badge className="border border-[#E6E8EF] bg-white font-medium text-[#667085] tabular-nums">
              {items.length} {items.length === 1 ? "item" : "items"}
            </Badge>
          </div>
        </div>

        <div
          role="group"
          aria-label="Filter requirements by status or flag"
          className="flex flex-wrap items-center gap-1.5"
        >
          {filterOptions.map((option) => {
            const active = filter === option.key;
            return (
              <button
                key={option.key}
                type="button"
                aria-pressed={active}
                onClick={() => setFilter(option.key)}
                className={cn(
                  "inline-flex min-h-[32px] items-center gap-1.5 rounded-[8px] border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9] focus-visible:ring-offset-1",
                  active
                    ? "border-[#5955D9]/35 bg-[#EEF0FC] text-[#433FC2]"
                    : "border-[#E6E8EF] bg-white text-[#667085] hover:bg-[#F7F8FA] hover:text-[#171923]",
                )}
              >
                <span>{option.label}</span>
                <span className="tabular-nums opacity-80">({option.count})</span>
              </button>
            );
          })}
        </div>
      </CardHeader>

      <CardContent className="space-y-6 pt-5">
        {visibleSections.map((section) => {
          const sectionItems = grouped[section.status];

          return (
            <section
              key={section.status}
              aria-labelledby={`findings-section-${section.status}`}
              className="space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6E8EF] pb-2">
                <div className="flex items-center gap-2">
                  <StatusBadge kind={section.status} />
                  <h3
                    id={`findings-section-${section.status}`}
                    className="text-sm font-semibold text-[#171923]"
                  >
                    {section.status} ({sectionItems.length})
                  </h3>
                </div>
                <p className="text-xs text-[#667085]">{section.description}</p>
              </div>

              {sectionItems.length === 0 ? (
                <p className="rounded-[10px] border border-dashed border-[#E6E8EF] bg-[#F7F8FA] px-3.5 py-3 text-xs text-[#667085]">
                  {filter === "all" ? section.emptyText : `No ${section.status} items match the selected filter.`}
                </p>
              ) : (
                <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
                  {sectionItems.map((item) => (
                    <RequirementItemCard
                      key={item.id}
                      item={item}
                      rawText={rawText}
                      editState={editsByItemId?.[item.id]}
                      onUpdateEdit={onUpdateEdit}
                      onResetEdit={onResetEdit}
                      editsDisabled={editsDisabled}
                    />
                  ))}
                </div>
              )}
            </section>
          );
        })}
      </CardContent>
    </Card>
  );
}
