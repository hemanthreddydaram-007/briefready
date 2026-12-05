"use client";

import { StatusBadge, type StatusBadgeKind } from "@/components/badges/StatusBadge";
import { ChecklistPanel } from "@/components/brief/ChecklistPanel";
import { EditableBriefPanel } from "@/components/brief/EditableBriefPanel";
import { QuestionsPanel } from "@/components/brief/QuestionsPanel";
import { SuggestionsPanel } from "@/components/brief/SuggestionsPanel";
import { FindingsPanel } from "@/components/findings/FindingsPanel";
import { RequestInputPanel } from "@/components/input/RequestInputPanel";
import { PrivacyNotice } from "@/components/layout/PrivacyNotice";
import { StatusBanners } from "@/components/states/StatusBanners";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useWorkspaceStore } from "@/state/useWorkspaceStore";

const PREVIEW_BADGE_KINDS: readonly StatusBadgeKind[] = [
  "Confirmed",
  "Unclear",
  "Missing",
  "Conflict",
  "Vagueness",
  "Needs human review",
  "Suggestion",
];

interface PreviewSection {
  title: string;
  description: string;
}

const OUTPUT_PREVIEW_SECTIONS: readonly PreviewSection[] = [
  {
    title: "Extracted Findings & Source Quotes",
    description:
      "Every requirement grouped under Confirmed, Unclear, or Missing with verbatim quote highlighting and ambiguity warnings.",
  },
  {
    title: "Editable Draft Brief & 1-to-1 Checklist",
    description:
      "Confirmed, Unverified, and To-be-confirmed scope entries with local freelancer edits preserved across semantic audit retries.",
  },
  {
    title: "Prioritized Questions",
    description:
      "Ranked client clarification questions (conflict questions prioritized first) mapped to related requirement items.",
  },
  {
    title: "Suggestions",
    description:
      "Advisory items labelled \"Suggestion — not client-confirmed\" remain strictly isolated from confirmed scope.",
  },
];

/**
 * Renders the M0 frozen contract taxonomy and output overview when no analysis
 * result is loaded yet.
 */
function ContractTaxonomyPreviewCard() {
  return (
    <Card className="flex h-full flex-col">
      <CardHeader>
        <CardTitle>M0 Contract Taxonomy &amp; Output Preview</CardTitle>
        <CardDescription>
          Greyscale-legible requirement status and flag tokens defined by the frozen M0 contract.
          Submit a client request to populate live findings, brief, checklist, and questions.
        </CardDescription>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-5">
        <div className="space-y-2 rounded-md border border-border bg-muted/30 p-3.5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Contract Status &amp; Flag Taxonomy
          </p>
          <div className="flex flex-wrap gap-2">
            {PREVIEW_BADGE_KINDS.map((kind) => (
              <StatusBadge key={kind} kind={kind} />
            ))}
          </div>
        </div>

        <div className="flex flex-1 flex-col gap-3">
          {OUTPUT_PREVIEW_SECTIONS.map((section) => (
            <div
              key={section.title}
              className="rounded-md border border-dashed border-border bg-background p-3.5"
            >
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">{section.title}</h2>
                <span className="text-xs text-muted-foreground">Awaiting analysis</span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                {section.description}
              </p>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

/**
 * BriefReady M2 workspace integrating health/outage/retry banners, raw input bounds,
 * extracted requirement findings with verbatim quotes, editable brief, checklist,
 * prioritized client questions, and isolated advisory suggestions.
 */
export default function WorkspacePage() {
  const {
    rawText,
    setRawText,
    healthState,
    healthError,
    lastCheckedAt,
    checkBackendHealth,
    analysisState,
    analysisError,
    analysisRetryable,
    retryTerminalError,
    analysisResult,
    editsByItemId,
    checklistCheckedByItemId,
    runAnalysis,
    runRetryAudit,
    updateBriefEdit,
    toggleChecklistItem,
  } = useWorkspaceStore();

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-5 px-4 py-6 sm:px-6 lg:px-8">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">BriefReady</h1>
            <Badge className="border border-border bg-muted font-medium text-foreground">
              Two-Step AI Workspace
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Turn informal client requests into evidence-backed briefs, open questions, and clear
            scope boundaries.
          </p>
        </div>

        {analysisResult && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge className="border border-border bg-background font-medium text-foreground">
              Audit: {analysisResult.audit_status === "verified" ? "Verified" : "Unavailable"}
            </Badge>
            <Badge className="border border-border bg-muted font-mono text-[11px] text-muted-foreground">
              {analysisResult.request_id}
            </Badge>
          </div>
        )}
      </header>

      <PrivacyNotice />

      <StatusBanners
        healthState={healthState}
        healthError={healthError}
        lastCheckedAt={lastCheckedAt}
        onRetryHealth={checkBackendHealth}
        analysisState={analysisState}
        analysisError={analysisError}
        analysisRetryable={analysisRetryable}
        retryTerminalError={retryTerminalError}
        auditStatus={analysisResult?.audit_status ?? null}
        warningBanner={analysisResult?.warning_banner ?? null}
        retryAuditAvailable={analysisResult?.retry_audit_available ?? false}
        onRetryAnalysis={runAnalysis}
        onRetryAudit={runRetryAudit}
      />

      <section
        aria-label="BriefReady Workspace"
        className="grid grid-cols-1 gap-6 lg:grid-cols-2"
      >
        <RequestInputPanel
          rawText={rawText}
          onChangeRawText={setRawText}
          onAnalyze={runAnalysis}
          analysisState={analysisState}
        />

        {analysisResult === null ? (
          <ContractTaxonomyPreviewCard />
        ) : (
          <EditableBriefPanel
            result={analysisResult}
            editsByItemId={editsByItemId}
            checklistCheckedByItemId={checklistCheckedByItemId}
            onUpdateEdit={updateBriefEdit}
          />
        )}
      </section>

      {analysisResult !== null && (
        <div className="flex flex-col gap-6">
          <FindingsPanel
            items={analysisResult.items}
            projectTypeDetected={analysisResult.project_type_detected}
            rawText={rawText}
          />

          <section
            aria-label="Checklist and Client Questions"
            className="grid grid-cols-1 gap-6 lg:grid-cols-2"
          >
            <ChecklistPanel
              checklist={analysisResult.brief.checklist}
              checkedByItemId={checklistCheckedByItemId}
              onToggleItem={toggleChecklistItem}
              editsByItemId={editsByItemId}
            />

            <QuestionsPanel questions={analysisResult.questions} />
          </section>

          <SuggestionsPanel suggestions={analysisResult.suggestions} />
        </div>
      )}
    </main>
  );
}
