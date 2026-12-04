"use client";

import { AlertCircle, ShieldAlert } from "lucide-react";
import { StatusBadge } from "@/components/badges/StatusBadge";
import { QuoteCardList } from "@/components/evidence/QuoteCardList";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type {
  AuditDisposition,
  PrimaryStatus,
  RequirementCategory,
  RequirementItem,
} from "@/types/api";

export interface FindingsPanelProps {
  items: RequirementItem[];
  projectTypeDetected?: string;
  rawText?: string;
}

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
      "Ambiguous, conflicting, failed-quote, or pending-audit requirements that need clarification or human review.",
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

/**
 * Groups requirement items into the three exclusive M0 primary status buckets.
 */
function groupItemsByPrimaryStatus(
  items: RequirementItem[]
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

/**
 * Renders a single extracted requirement item with its status, independent flags,
 * conflict/unresolved/audit metadata, and source evidence card.
 */
function RequirementItemCard({
  item,
  rawText,
}: {
  item: RequirementItem;
  rawText?: string;
}) {
  const hasConflictInfo =
    item.flags.includes("Conflict") ||
    item.conflict_id !== null ||
    item.conflict_summary !== null;

  return (
    <article
      data-item-id={item.id}
      className="space-y-3 rounded-lg border border-border bg-card p-4 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge kind={item.status} />
          {item.flags.map((flag) => (
            <StatusBadge key={flag} kind={flag} />
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <Badge className="border border-border bg-muted font-medium text-foreground">
            {CATEGORY_LABELS[item.category]}
          </Badge>
          <Badge className="border border-border bg-background font-mono text-[11px] text-muted-foreground">
            {item.id}
          </Badge>
        </div>
      </div>

      <p className="text-sm font-medium leading-snug text-foreground">{item.summary}</p>

      {hasConflictInfo && (
        <div
          role="note"
          className="flex items-start gap-2 rounded-md border border-red-900/30 bg-red-50/70 px-3 py-2 text-xs text-red-950"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-800" aria-hidden="true" />
          <div className="space-y-0.5">
            <p className="font-semibold">
              Conflict{item.conflict_id ? ` (${item.conflict_id})` : ""}
            </p>
            {item.conflict_summary && <p>{item.conflict_summary}</p>}
          </div>
        </div>
      )}

      {item.unresolved_reason && (
        <div className="rounded-md border border-border bg-muted/40 px-3 py-2 text-xs text-foreground">
          <span className="font-semibold">Unresolved reason: </span>
          <span>{item.unresolved_reason}</span>
        </div>
      )}

      {item.audit_note && (
        <div className="flex items-start gap-2 rounded-md border border-amber-700/40 bg-amber-50/70 px-3 py-2 text-xs text-amber-950">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-800" aria-hidden="true" />
          <div>
            <span className="font-semibold">
              Semantic audit ({DISPOSITION_LABELS[item.audit_disposition]}):{" "}
            </span>
            <span>{item.audit_note}</span>
          </div>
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
 * Displays extracted requirement findings grouped strictly across the three M0
 * primary statuses (`Confirmed`, `Unclear`, `Missing`) with independent flags and quotes.
 */
export function FindingsPanel({
  items,
  projectTypeDetected,
  rawText,
}: FindingsPanelProps) {
  const grouped = groupItemsByPrimaryStatus(items);

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-1">
            <CardTitle>Extracted Requirement Findings</CardTitle>
            <CardDescription>
              Grouped across the three primary statuses (Confirmed, Unclear, Missing) with
              independent Conflict, Vagueness, and Needs human review flags.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {projectTypeDetected && (
              <Badge className="border border-border bg-muted font-medium text-foreground">
                Project type: {projectTypeDetected}
              </Badge>
            )}
            <Badge className="border border-border bg-background font-medium text-muted-foreground tabular-nums">
              {items.length} {items.length === 1 ? "item" : "items"}
            </Badge>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-6">
        {PRIMARY_STATUS_SECTIONS.map((section) => {
          const sectionItems = grouped[section.status];

          return (
            <section
              key={section.status}
              aria-labelledby={`findings-section-${section.status}`}
              className="space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
                <div className="flex items-center gap-2">
                  <StatusBadge kind={section.status} />
                  <h3
                    id={`findings-section-${section.status}`}
                    className="text-sm font-semibold text-foreground"
                  >
                    {section.status} ({sectionItems.length})
                  </h3>
                </div>
                <p className="text-xs text-muted-foreground">{section.description}</p>
              </div>

              {sectionItems.length === 0 ? (
                <p className="rounded-md border border-dashed border-border bg-muted/20 px-3.5 py-3 text-xs text-muted-foreground">
                  {section.emptyText}
                </p>
              ) : (
                <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                  {sectionItems.map((item) => (
                    <RequirementItemCard key={item.id} item={item} rawText={rawText} />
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
