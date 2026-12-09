"use client";

import * as React from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  FileText,
  ShieldAlert,
} from "lucide-react";
import { ChecklistPanel } from "@/components/brief/ChecklistPanel";
import { EditableBriefPanel } from "@/components/brief/EditableBriefPanel";
import { QuestionsPanel } from "@/components/brief/QuestionsPanel";
import { SuggestionsPanel } from "@/components/brief/SuggestionsPanel";
import { FindingsPanel } from "@/components/findings/FindingsPanel";
import { RequestInputPanel } from "@/components/input/RequestInputPanel";
import type { AnalysisConnectionState } from "@/components/states/StatusBanners";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { countUnicodeCodePoints } from "@/lib/validation/inputBounds";
import type { AnalyzeResponse, ClientBriefEditState } from "@/types/api";

export type WorkspaceTabId =
  | "overview"
  | "requirements"
  | "brief"
  | "questions"
  | "suggestions";

export interface ResultsWorkspaceProps {
  result: AnalyzeResponse;
  rawText: string;
  onChangeRawText: (value: string) => void;
  onAnalyze: () => void | Promise<void>;
  analysisState: AnalysisConnectionState;
  editsByItemId: Record<string, ClientBriefEditState>;
  checklistCheckedByItemId: Record<string, boolean>;
  onUpdateEdit: (itemId: string, editedText: string) => void;
  onResetEdit?: (itemId: string) => void;
  onToggleChecklistItem: (itemId: string) => void;
}

/**
 * Tabbed SaaS results workspace featuring an analysis operational header,
 * compact metric summary, keyboard-accessible segmented tabs, and isolated views
 * for Overview, Requirements, Draft Brief + Checklist, Questions, and Suggestions.
 */
export function ResultsWorkspace({
  result,
  rawText,
  onChangeRawText,
  onAnalyze,
  analysisState,
  editsByItemId,
  checklistCheckedByItemId,
  onUpdateEdit,
  onResetEdit,
  onToggleChecklistItem,
}: ResultsWorkspaceProps) {
  const [activeTab, setActiveTab] = React.useState<WorkspaceTabId>("overview");
  const [showSourceEditor, setShowSourceEditor] = React.useState(false);
  const tabRefs = React.useRef<Array<HTMLButtonElement | null>>([]);

  const confirmedCount = result.items.filter((item) => item.status === "Confirmed").length;
  const unclearCount = result.items.filter((item) => item.status === "Unclear").length;
  const missingCount = result.items.filter((item) => item.status === "Missing").length;
  const briefCount =
    result.brief.confirmed_entries.length +
    result.brief.unverified_entries.length +
    result.brief.to_be_confirmed_entries.length;
  const checkedCount = result.brief.checklist.filter(
    (entry) => checklistCheckedByItemId[entry.item_id],
  ).length;
  const rawCodePoints = countUnicodeCodePoints(rawText);

  const tabs: Array<{ id: WorkspaceTabId; label: string; count?: number }> = [
    { id: "overview", label: "Overview" },
    { id: "requirements", label: "Requirements", count: result.items.length },
    { id: "brief", label: "Draft brief", count: briefCount },
    { id: "questions", label: "Questions", count: result.questions.length },
    { id: "suggestions", label: "Suggestions", count: result.suggestions.length },
  ];

  function handleTabKeyDown(event: React.KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") {
      nextIndex = (index + 1) % tabs.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + tabs.length) % tabs.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = tabs.length - 1;
    }

    if (nextIndex !== null) {
      event.preventDefault();
      const targetTab = tabs[nextIndex];
      setActiveTab(targetTab.id);
      tabRefs.current[nextIndex]?.focus();
    }
  }

  const isUnavailableError = analysisState === "error";
  const isVerified = result.audit_status === "verified";
  const sortedQuestions = React.useMemo(
    () => [...result.questions].sort((a, b) => a.priority_rank - b.priority_rank),
    [result.questions],
  );

  return (
    <div className="space-y-5">
      {/* Collapsible source input drawer so raw text remains editable without crowding results */}
      <div className="rounded-[12px] border border-[#E6E8EF] bg-white">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
          <div className="flex min-w-0 flex-1 items-center gap-2 text-xs">
            <FileText className="h-3.5 w-3.5 shrink-0 text-[#5955D9]" aria-hidden="true" />
            <span className="shrink-0 font-medium text-[#171923]">Source request</span>
            <span className="hidden truncate text-[#667085] sm:inline">
              — {rawText.trim().slice(0, 96)}
              {rawText.trim().length > 96 ? "..." : ""}
            </span>
            <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#667085]">
              ({rawCodePoints.toLocaleString()} chars)
            </span>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setShowSourceEditor((prev) => !prev)}
            aria-expanded={showSourceEditor}
            aria-controls="collapsible-source-input"
            className="shrink-0 text-xs"
          >
            <span>{showSourceEditor ? "Hide input" : "Edit & re-run"}</span>
            <ChevronDown
              className={cn(
                "ml-1 h-3.5 w-3.5 transition-transform duration-150",
                showSourceEditor && "rotate-180",
              )}
              aria-hidden="true"
            />
          </Button>
        </div>

        {showSourceEditor && (
          <div id="collapsible-source-input" className="border-t border-[#E6E8EF] p-4">
            <RequestInputPanel
              rawText={rawText}
              onChangeRawText={onChangeRawText}
              onAnalyze={onAnalyze}
              analysisState={analysisState}
              compact
            />
          </div>
        )}
      </div>

      {/* 5.A Analysis Header */}
      <section
        aria-label="Analysis summary header"
        className="rounded-[14px] border border-[#E6E8EF] bg-white p-4 shadow-[0_1px_2px_rgba(23,25,35,0.04)] sm:p-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <p className="text-xs font-medium uppercase tracking-wide text-[#667085]">
              Project Scope Analysis
            </p>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-semibold tracking-tight text-[#171923] sm:text-xl">
                {result.project_type_detected}
              </h2>
              <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-mono text-[11px] text-[#667085]">
                {result.request_id}
              </Badge>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isVerified ? (
              <Badge className="border border-[#16865B]/30 bg-[#ECFDF5] px-2.5 py-1 text-xs font-semibold text-[#0F5C3E]">
                <CheckCircle2 className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                Audit: Verified
              </Badge>
            ) : (
              <Badge className="border border-[#B7791F]/40 bg-[#FFFBEB] px-2.5 py-1 text-xs font-semibold text-[#78350F]">
                <AlertTriangle className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                Audit: Unavailable
              </Badge>
            )}

            {isUnavailableError ? (
              <Badge className="border border-[#C24145]/35 bg-[#FEF2F2] px-2.5 py-1 text-xs font-semibold text-[#991B1B]">
                <ShieldAlert className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                Analysis unavailable
              </Badge>
            ) : (
              <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] px-2.5 py-1 text-xs font-medium text-[#667085]">
                {isVerified ? "Semantic audit passed" : "Unverified draft"}
              </Badge>
            )}
          </div>
        </div>

        {/* 5.B Compact Summary Overview Strip */}
        <dl className="mt-4 grid grid-cols-1 gap-px overflow-hidden rounded-[10px] border border-[#E6E8EF] bg-[#E6E8EF] sm:grid-cols-2 lg:grid-cols-4">
          <div className="bg-[#F7F8FA] px-4 py-3">
            <dt className="flex items-center gap-2 text-xs font-medium text-[#667085]">
              <span className="h-2 w-2 rounded-full bg-[#16865B]" aria-hidden="true" />
              Confirmed requirements
            </dt>
            <dd className="mt-1 flex items-baseline gap-2">
              <span className="text-xl font-semibold tabular-nums text-[#171923]">
                {confirmedCount}
              </span>
              <span className="text-xs text-[#667085]">
                {isVerified ? "Evidence & audit verified" : "Held back until audited"}
              </span>
            </dd>
          </div>

          <div className="bg-[#F7F8FA] px-4 py-3">
            <dt className="flex items-center gap-2 text-xs font-medium text-[#667085]">
              <span className="h-2 w-2 rounded-full bg-[#B7791F]" aria-hidden="true" />
              To-be-confirmed requirements
            </dt>
            <dd className="mt-1 flex items-baseline gap-2">
              <span className="text-xl font-semibold tabular-nums text-[#171923]">
                {unclearCount}
              </span>
              <span className="text-xs text-[#667085]">Unclear or pending review</span>
            </dd>
          </div>

          <div className="bg-[#F7F8FA] px-4 py-3">
            <dt className="flex items-center gap-2 text-xs font-medium text-[#667085]">
              <span className="h-2 w-2 rounded-full bg-[#667085]" aria-hidden="true" />
              Missing decisions
            </dt>
            <dd className="mt-1 flex items-baseline gap-2">
              <span className="text-xl font-semibold tabular-nums text-[#171923]">
                {missingCount}
              </span>
              <span className="text-xs text-[#667085]">
                {missingCount === 0 ? "No omitted client details" : "Not provided in client text"}
              </span>
            </dd>
          </div>

          <div className="bg-[#F7F8FA] px-4 py-3">
            <dt className="flex items-center gap-2 text-xs font-medium text-[#667085]">
              <span className="h-2 w-2 rounded-full bg-[#5955D9]" aria-hidden="true" />
              Checklist progress
            </dt>
            <dd className="mt-1 flex items-baseline gap-2">
              <span className="text-xl font-semibold tabular-nums text-[#171923]">
                {checkedCount} / {result.brief.checklist.length}
              </span>
              <span className="text-xs text-[#667085]">Internal review tracking</span>
            </dd>
          </div>
        </dl>
      </section>

      {/* 5.C Segmented Tab Navigation */}
      <div className="space-y-4">
        <div
          role="tablist"
          aria-label="Analysis results views"
          className="flex items-center gap-1 overflow-x-auto rounded-[12px] border border-[#E6E8EF] bg-white p-1.5 shadow-[0_1px_2px_rgba(23,25,35,0.03)]"
        >
          {tabs.map((tab, index) => {
            const isSelected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[index] = el;
                }}
                id={`tab-${tab.id}`}
                role="tab"
                type="button"
                aria-selected={isSelected}
                aria-controls={`tabpanel-${tab.id}`}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => setActiveTab(tab.id)}
                onKeyDown={(event) => handleTabKeyDown(event, index)}
                className={cn(
                  "inline-flex min-h-[38px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-[8px] px-3.5 py-1.5 text-xs font-medium transition-colors sm:text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9] focus-visible:ring-offset-1",
                  isSelected
                    ? "bg-[#5955D9] text-white shadow-sm"
                    : "text-[#667085] hover:bg-[#F7F8FA] hover:text-[#171923]",
                )}
              >
                <span>{tab.label}</span>
                {typeof tab.count === "number" && (
                  <span
                    className={cn(
                      "rounded-full px-1.5 py-0.5 text-[11px] tabular-nums leading-none",
                      isSelected ? "bg-white/20 text-white" : "bg-[#F1F3F7] text-[#667085]",
                    )}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Active Tab Panel */}
        <div
          id={`tabpanel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`tab-${activeTab}`}
          className="min-w-0"
        >
          {activeTab === "overview" && (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              <div className="min-w-0 space-y-5 lg:col-span-7">
                <ChecklistPanel
                  checklist={result.brief.checklist}
                  checkedByItemId={checklistCheckedByItemId}
                  onToggleItem={onToggleChecklistItem}
                  editsByItemId={editsByItemId}
                />

                <Card>
                  <CardHeader className="flex flex-row items-center justify-between gap-2 border-b border-[#E6E8EF]/70 pb-3.5">
                    <CardTitle className="text-sm font-semibold text-[#171923]">
                      Quick Actions &amp; Workspace Jumps
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-wrap gap-2.5 pt-4">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setActiveTab("brief")}
                    >
                      Open Draft Brief &amp; Copy
                      <ArrowRight className="ml-1.5 h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setActiveTab("requirements")}
                    >
                      Inspect All {result.items.length} Requirements
                      <ArrowRight className="ml-1.5 h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </CardContent>
                </Card>
              </div>

              <div className="min-w-0 space-y-5 lg:col-span-5">
                <Card>
                  <CardHeader className="flex flex-row items-center justify-between gap-2 border-b border-[#E6E8EF]/70 pb-3.5">
                    <CardTitle className="text-sm font-semibold text-[#171923]">
                      Top Clarification Questions
                    </CardTitle>
                    <button
                      type="button"
                      onClick={() => setActiveTab("questions")}
                      className="text-xs font-medium text-[#5955D9] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9]"
                    >
                      View all ({sortedQuestions.length})
                    </button>
                  </CardHeader>
                  <CardContent className="pt-4">
                    {sortedQuestions.length === 0 ? (
                      <p className="text-xs text-[#667085]">No open client questions.</p>
                    ) : (
                      <ol className="space-y-2.5">
                        {sortedQuestions.slice(0, 3).map((q) => (
                          <li
                            key={q.id}
                            className="rounded-[10px] border border-[#E6E8EF] bg-[#F7F8FA] p-3 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[#5955D9] tabular-nums">
                                Priority #{q.priority_rank}
                              </span>
                              {q.is_conflict_question && (
                                <span className="font-semibold text-[#C24145]">Conflict</span>
                              )}
                            </div>
                            <p className="mt-1 leading-relaxed text-[#171923]">{q.question}</p>
                          </li>
                        ))}
                      </ol>
                    )}
                  </CardContent>
                </Card>

                <SuggestionsPanel suggestions={result.suggestions} />
              </div>
            </div>
          )}

          {activeTab === "requirements" && (
            <FindingsPanel
              items={result.items}
              projectTypeDetected={result.project_type_detected}
              rawText={rawText}
              editsByItemId={editsByItemId}
              onUpdateEdit={onUpdateEdit}
              onResetEdit={onResetEdit}
              editsDisabled={analysisState === "retrying" || analysisState === "analyzing"}
            />
          )}

          {activeTab === "brief" && (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              <div className="min-w-0 lg:col-span-8">
                <EditableBriefPanel
                  result={result}
                  editsByItemId={editsByItemId}
                  checklistCheckedByItemId={checklistCheckedByItemId}
                  onUpdateEdit={onUpdateEdit}
                  onResetEdit={onResetEdit}
                  disabled={analysisState === "retrying" || analysisState === "analyzing"}
                />
              </div>
              <div className="min-w-0 lg:col-span-4">
                <ChecklistPanel
                  checklist={result.brief.checklist}
                  checkedByItemId={checklistCheckedByItemId}
                  onToggleItem={onToggleChecklistItem}
                  editsByItemId={editsByItemId}
                />
              </div>
            </div>
          )}

          {activeTab === "questions" && <QuestionsPanel questions={result.questions} />}

          {activeTab === "suggestions" && <SuggestionsPanel suggestions={result.suggestions} />}
        </div>
      </div>
    </div>
  );
}
