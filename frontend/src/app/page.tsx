"use client";

import * as React from "react";
import { CheckCircle2, FileSearch, MessageSquareWarning } from "lucide-react";
import { RequestInputPanel } from "@/components/input/RequestInputPanel";
import { PrivacyNotice } from "@/components/layout/PrivacyNotice";
import { StatusBanners } from "@/components/states/StatusBanners";
import { ResultsWorkspace } from "@/components/workspace/ResultsWorkspace";
import { WorkspaceHeader } from "@/components/workspace/WorkspaceHeader";
import { useWorkspaceStore } from "@/state/useWorkspaceStore";

const LANDING_CAPABILITIES = [
  {
    icon: CheckCircle2,
    title: "Evidence-backed extraction",
    description:
      "Every confirmed requirement must match a literal source quote and pass independent audit.",
  },
  {
    icon: FileSearch,
    title: "Safe brief & checklist",
    description:
      "Confirmed, unverified, and open items stay partitioned while keeping local freelancer edits clearly marked.",
  },
  {
    icon: MessageSquareWarning,
    title: "Questions & isolated suggestions",
    description:
      "Ranked clarification questions highlight conflicts and missing decisions; suggestions stay outside scope.",
  },
] as const;

/**
 * BriefReady main SaaS workspace uniting global shell navigation, input-focused landing flow,
 * operational banners, and tabbed scope analysis results.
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
    resetBriefEdit,
    toggleChecklistItem,
  } = useWorkspaceStore();

  const [isHelpOpen, setIsHelpOpen] = React.useState(false);

  return (
    <div className="flex min-h-screen flex-col bg-[#F7F8FA] text-[#171923]">
      <WorkspaceHeader
        healthState={healthState}
        lastCheckedAt={lastCheckedAt}
        onRetryHealth={checkBackendHealth}
        hasResults={analysisResult !== null}
        isHelpOpen={isHelpOpen}
        onToggleHelp={() => setIsHelpOpen((prev) => !prev)}
      />

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-5 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        {isHelpOpen && (
          <section
            id="workspace-privacy-guide"
            aria-label="Workflow and privacy help"
            className="space-y-3 rounded-[14px] border border-[#E6E8EF] bg-white p-4 shadow-[0_1px_2px_rgba(23,25,35,0.04)]"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-[#171923]">How BriefReady Works</h2>
              <button
                type="button"
                onClick={() => setIsHelpOpen(false)}
                className="text-xs font-medium text-[#667085] hover:text-[#171923] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9]"
              >
                Close
              </button>
            </div>
            <p className="text-xs leading-relaxed text-[#667085]">
              1. Paste the raw client message verbatim (no trimming or normalization). 2. Call 1
              extracts requirements and Python verifies literal quotes. 3. Call 2 runs a downgrade-only
              semantic audit — if Call 2 is unavailable, BriefReady outputs an Unverified Draft
              instead of unverified commitments.
            </p>
            <PrivacyNotice />
          </section>
        )}

        <StatusBanners
          healthState={healthState}
          healthError={healthError}
          lastCheckedAt={lastCheckedAt}
          onRetryHealth={checkBackendHealth}
          hideHealthyBanner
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

        {analysisResult === null ? (
          <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
            <section className="space-y-2 pt-1">
              <h1 className="text-2xl font-semibold tracking-tight text-[#171923] sm:text-3xl">
                Turn client conversations into clear project scope.
              </h1>
              <p className="max-w-2xl text-sm leading-relaxed text-[#667085] sm:text-base">
                Understand what your client requested, what still needs clarification, and what
                should never become an assumed commitment.
              </p>
            </section>

            <RequestInputPanel
              rawText={rawText}
              onChangeRawText={setRawText}
              onAnalyze={runAnalysis}
              analysisState={analysisState}
            />

            {!isHelpOpen && <PrivacyNotice />}

            <section aria-label="What BriefReady delivers" className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
              {LANDING_CAPABILITIES.map((item) => {
                const Icon = item.icon;
                return (
                  <div
                    key={item.title}
                    className="rounded-[12px] border border-[#E6E8EF] bg-white p-4 shadow-[0_1px_2px_rgba(23,25,35,0.02)]"
                  >
                    <Icon className="h-4 w-4 text-[#5955D9]" aria-hidden="true" />
                    <h2 className="mt-2.5 text-sm font-semibold text-[#171923]">{item.title}</h2>
                    <p className="mt-1 text-xs leading-relaxed text-[#667085]">{item.description}</p>
                  </div>
                );
              })}
            </section>
          </div>
        ) : (
          <ResultsWorkspace
            result={analysisResult}
            rawText={rawText}
            onChangeRawText={setRawText}
            onAnalyze={runAnalysis}
            analysisState={analysisState}
            editsByItemId={editsByItemId}
            checklistCheckedByItemId={checklistCheckedByItemId}
            onUpdateEdit={updateBriefEdit}
            onResetEdit={resetBriefEdit}
            onToggleChecklistItem={toggleChecklistItem}
          />
        )}
      </main>
    </div>
  );
}
