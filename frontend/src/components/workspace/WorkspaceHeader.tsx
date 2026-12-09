"use client";

import * as React from "react";
import { CheckCircle2, HelpCircle, Loader2, RefreshCw, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { HealthConnectionState } from "@/state/useWorkspaceStore";

export interface WorkspaceHeaderProps {
  healthState: HealthConnectionState;
  lastCheckedAt: string | null;
  onRetryHealth: () => void;
  hasResults: boolean;
  onToggleHelp?: () => void;
  isHelpOpen?: boolean;
}

function formatShortTime(iso: string | null): string | null {
  if (!iso) {
    return null;
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/**
 * Restrained top application shell combining the BriefReady identity, workspace scope label,
 * live backend readiness indicator, and privacy/workflow help trigger.
 */
export function WorkspaceHeader({
  healthState,
  lastCheckedAt,
  onRetryHealth,
  hasResults,
  onToggleHelp,
  isHelpOpen = false,
}: WorkspaceHeaderProps) {
  const checkedLabel = formatShortTime(lastCheckedAt);

  return (
    <header className="border-b border-[#E6E8EF] bg-white">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-2.5">
          <span
            aria-hidden="true"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#5955D9] text-white shadow-sm"
          >
            <svg viewBox="0 0 20 20" fill="none" className="h-4 w-4">
              <path
                d="M4.5 5.5H15.5M4.5 10H11.5M4.5 14.5H9.5"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <path
                d="M13 13.5L14.5 15L17 11.5"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>

          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="text-base font-semibold tracking-tight text-[#171923]">
              BriefReady
            </span>
            <span className="hidden h-4 w-px bg-[#E6E8EF] sm:inline-block" aria-hidden="true" />
            <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-medium text-[#667085]">
              {hasResults ? "Analysis Workspace" : "Scope Workspace"}
            </Badge>
          </div>
        </div>

        <nav
          aria-label="Workspace utilities"
          className="flex flex-wrap items-center gap-2"
        >
          {healthState === "connected" && (
            <span
              role="status"
              title={checkedLabel ? `Last health check at ${checkedLabel}` : "Backend reachable"}
              className="inline-flex min-h-[32px] items-center gap-1.5 rounded-[8px] border border-[#16865B]/25 bg-[#ECFDF5] px-2.5 py-1 text-xs font-medium text-[#0F5C3E]"
            >
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Service ready</span>
            </span>
          )}

          {(healthState === "checking" || healthState === "waking") && (
            <span
              role="status"
              className="inline-flex min-h-[32px] items-center gap-1.5 rounded-[8px] border border-[#E6E8EF] bg-[#F7F8FA] px-2.5 py-1 text-xs font-medium text-[#667085]"
            >
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#5955D9]" aria-hidden="true" />
              <span>{healthState === "waking" ? "Waking service" : "Connecting"}</span>
            </span>
          )}

          {healthState === "error" && (
            <button
              type="button"
              onClick={onRetryHealth}
              className="inline-flex min-h-[32px] items-center gap-1.5 rounded-[8px] border border-[#C24145]/30 bg-[#FEF2F2] px-2.5 py-1 text-xs font-medium text-[#991B1B] transition-colors hover:bg-[#FEE2E2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9]"
            >
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Service offline</span>
              <RefreshCw className="h-3 w-3 shrink-0" aria-hidden="true" />
            </button>
          )}

          {onToggleHelp && (
            <button
              type="button"
              onClick={onToggleHelp}
              aria-expanded={isHelpOpen}
              aria-controls="workspace-privacy-guide"
              className="inline-flex min-h-[32px] items-center gap-1.5 rounded-[8px] border border-[#E6E8EF] bg-white px-2.5 py-1 text-xs font-medium text-[#667085] transition-colors hover:bg-[#F7F8FA] hover:text-[#171923] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9]"
            >
              <HelpCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Privacy &amp; Workflow</span>
            </button>
          )}
        </nav>
      </div>
    </header>
  );
}
