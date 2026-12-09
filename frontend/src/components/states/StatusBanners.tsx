"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { HealthConnectionState } from "@/state/useWorkspaceStore";
import { type AuditStatus, UNVERIFIED_BANNER_TEXT } from "@/types/api";

export type AnalysisConnectionState =
  | "idle"
  | "analyzing"
  | "retrying"
  | "waking"
  | "ready"
  | "error";

export interface StatusBannersProps {
  healthState: HealthConnectionState;
  healthError: string | null;
  lastCheckedAt: string | null;
  onRetryHealth: () => void;
  hideHealthyBanner?: boolean;
  analysisState?: AnalysisConnectionState;
  analysisError?: string | null;
  analysisRetryable?: boolean;
  retryTerminalError?: string | null;
  auditStatus?: AuditStatus | null;
  warningBanner?: string | null;
  retryAuditAvailable?: boolean;
  onRetryAnalysis?: () => void;
  onRetryAudit?: () => void;
}

/**
 * Formats an ISO timestamp for display while gracefully handling invalid strings.
 */
function formatLastChecked(lastCheckedAt: string | null): string | null {
  if (!lastCheckedAt) {
    return null;
  }

  const parsed = new Date(lastCheckedAt);
  if (Number.isNaN(parsed.getTime())) {
    return lastCheckedAt;
  }

  return parsed.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/**
 * Renders backend health connection status banners (`GET /health` only).
 * Never presents a health check retry as an AI analysis retry.
 */
function HealthStatusBanner({
  healthState,
  healthError,
  lastCheckedAt,
  onRetryHealth,
  hideHealthyBanner = false,
}: Pick<
  StatusBannersProps,
  "healthState" | "healthError" | "lastCheckedAt" | "onRetryHealth" | "hideHealthyBanner"
>) {
  const formattedTime = formatLastChecked(lastCheckedAt);

  if (healthState === "waking") {
    return (
      <Alert variant="warning" className="flex items-start gap-3">
        <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-[#B7791F]" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-semibold text-[#78350F]">Waking analysis service...</p>
          <p className="text-xs leading-relaxed text-[#854D0E]">
            Waiting for the backend health check (<code>GET /health</code>) to respond. Your pasted
            request remains safely in this browser.
          </p>
        </div>
      </Alert>
    );
  }

  if (healthState === "checking") {
    if (hideHealthyBanner) {
      return null;
    }
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-2 rounded-[10px] border border-[#E6E8EF] bg-white px-3.5 py-2 text-xs text-[#667085]"
      >
        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#5955D9]" aria-hidden="true" />
        <span>Checking backend availability via GET /health...</span>
      </div>
    );
  }

  if (healthState === "connected") {
    if (hideHealthyBanner) {
      return null;
    }
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex flex-wrap items-center justify-between gap-2 rounded-[10px] border border-[#E6E8EF] bg-white px-3.5 py-2 text-xs"
      >
        <div className="flex items-center gap-2">
          <Badge className="border border-[#16865B]/30 bg-[#ECFDF5] font-medium text-[#0F5C3E]">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            GET /health OK
          </Badge>
          <span className="text-[#667085]">Backend service reachable</span>
        </div>
        {formattedTime && (
          <span className="tabular-nums text-[#667085]">Last checked: {formattedTime}</span>
        )}
      </div>
    );
  }

  if (healthState === "error") {
    return (
      <Alert
        variant="destructive"
        className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#C24145]" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-semibold text-[#991B1B]">Backend health check unavailable</p>
            <p className="text-xs leading-relaxed text-[#991B1B]/90">
              {healthError ??
                "Could not confirm backend availability right now. Your pasted request is preserved."}
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onRetryHealth}
          className="shrink-0 border-[#C24145]/30 bg-white text-[#991B1B] hover:bg-[#FEF2F2]"
        >
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
          Retry Health Check
        </Button>
      </Alert>
    );
  }

  return null;
}

/**
 * Renders loading progress, cold-start waking, and error banners for AI analysis and Call 2 retries.
 */
function AnalysisStateBanner({
  analysisState,
  analysisError,
  analysisRetryable,
  retryAuditAvailable,
  suppressAuditRetryButton,
  onRetryAnalysis,
  onRetryAudit,
}: {
  analysisState: AnalysisConnectionState;
  analysisError: string | null;
  analysisRetryable: boolean;
  retryAuditAvailable: boolean;
  suppressAuditRetryButton: boolean;
  onRetryAnalysis?: () => void;
  onRetryAudit?: () => void;
}) {
  if (analysisState === "analyzing" || analysisState === "retrying") {
    const isRetrying = analysisState === "retrying";
    return (
      <Alert
        variant="default"
        role="status"
        aria-live="polite"
        className="space-y-3 border-[#5955D9]/25 bg-white shadow-[0_1px_2px_rgba(23,25,35,0.04)]"
      >
        <div className="flex items-start gap-3">
          <Loader2
            className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-[#5955D9]"
            aria-hidden="true"
          />
          <div className="min-w-0 flex-1 space-y-1">
            <p className="font-semibold text-[#171923]">
              {isRetrying ? "Retrying Call 2 semantic audit..." : "Running two-step analysis..."}
            </p>
            <p className="text-xs leading-relaxed text-[#667085]">
              {isRetrying
                ? "Re-verifying your signed snapshot and running Call 2 semantic audit only. Your input and edits remain preserved."
                : "Step 1: Extracting requirements & matching exact verbatim quotes. Step 2: Running independent semantic audit."}
            </p>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-2 pt-0.5" aria-hidden="true">
          <div className="h-1.5 rounded-full bg-[#5955D9]/70 motion-safe:animate-pulse" />
          <div className="h-1.5 rounded-full bg-[#5955D9]/35 motion-safe:animate-pulse" />
          <div className="h-1.5 rounded-full bg-[#E6E8EF]" />
        </div>
      </Alert>
    );
  }

  if (analysisState === "waking") {
    return (
      <Alert variant="warning" role="status" aria-live="polite" className="flex items-start gap-3">
        <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-[#B7791F]" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-semibold text-[#78350F]">Waking analysis service...</p>
          <p className="text-xs leading-relaxed text-[#854D0E]">
            The backend container is starting up. Your pasted request and any local edits remain
            safely in this browser.
          </p>
        </div>
      </Alert>
    );
  }

  if (analysisState === "error") {
    const canRetryAudit = retryAuditAvailable && Boolean(onRetryAudit);
    const retryHandler = canRetryAudit ? onRetryAudit : onRetryAnalysis;
    const retryLabel = canRetryAudit ? "Retry Semantic Audit" : "Retry Analysis";
    const showActionButton =
      analysisRetryable && Boolean(retryHandler) && !(canRetryAudit && suppressAuditRetryButton);

    return (
      <Alert
        variant="destructive"
        className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#C24145]" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-semibold text-[#991B1B]">Analysis could not be completed</p>
            <p className="text-xs leading-relaxed text-[#991B1B]/90">
              {analysisError ??
                "The analysis service encountered an error. Your pasted request and edits are preserved."}
            </p>
          </div>
        </div>
        {showActionButton && retryHandler && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={retryHandler}
            className="shrink-0 border-[#C24145]/30 bg-white text-[#991B1B] hover:bg-[#FEF2F2]"
          >
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {retryLabel}
          </Button>
        )}
      </Alert>
    );
  }

  return null;
}

/**
 * Renders the M0 v2.0 Call 2 outage banner (`UNVERIFIED DRAFT — semantic audit unavailable`)
 * with an independent Call 2 retry trigger.
 */
function UnverifiedAuditBanner({
  warningBanner,
  analysisState,
  retryAuditAvailable,
  retryTerminalError,
  onRetryAudit,
}: {
  warningBanner: string | null;
  analysisState: AnalysisConnectionState;
  retryAuditAvailable: boolean;
  retryTerminalError?: string | null;
  onRetryAudit?: () => void;
}) {
  const isRetrying = analysisState === "retrying";
  const isRetryDisabled =
    isRetrying || !onRetryAudit || !retryAuditAvailable || Boolean(retryTerminalError);
  const bannerTitle = warningBanner ?? UNVERIFIED_BANNER_TEXT;

  return (
    <Alert
      variant="warning"
      className="flex flex-col gap-3 border-[#B7791F]/50 bg-[#FFFBEB] sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-[#B7791F]" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-semibold tracking-tight text-[#78350F]">{bannerTitle}</p>
          <p className="text-xs leading-relaxed text-[#854D0E]">
            Call 1 candidate extraction succeeded, but Call 2 semantic audit could not complete.
            Candidate Confirmed items remain Unclear with Needs human review until semantic audit
            passes.
          </p>
          {retryTerminalError && (
            <p className="text-xs font-semibold text-[#991B1B]" role="note">
              {retryTerminalError}
            </p>
          )}
        </div>
      </div>
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={isRetryDisabled}
        onClick={onRetryAudit}
        className="shrink-0 border-[#B7791F]/40 bg-white font-semibold text-[#78350F] hover:bg-[#FEF3C7]"
      >
        {isRetrying ? (
          <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        ) : (
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
        )}
        Retry Semantic Audit
      </Button>
    </Alert>
  );
}

/**
 * Renders health connection status, active analysis/cold-start/error banners,
 * and the M0 v2.0 unverified draft banner when semantic audit is unavailable.
 */
export function StatusBanners({
  healthState,
  healthError,
  lastCheckedAt,
  onRetryHealth,
  hideHealthyBanner = false,
  analysisState = "idle",
  analysisError = null,
  analysisRetryable = false,
  retryTerminalError = null,
  auditStatus = null,
  warningBanner = null,
  retryAuditAvailable,
  onRetryAnalysis,
  onRetryAudit,
}: StatusBannersProps) {
  const showHealth = healthState !== "idle";
  const showAnalysis =
    analysisState === "analyzing" ||
    analysisState === "retrying" ||
    analysisState === "waking" ||
    analysisState === "error";
  const showUnverified = auditStatus === "unavailable";
  const canRetrySemanticAudit =
    !retryTerminalError && (retryAuditAvailable ?? showUnverified);

  const renderedHealthBanner = showHealth ? (
    <HealthStatusBanner
      healthState={healthState}
      healthError={healthError}
      lastCheckedAt={lastCheckedAt}
      onRetryHealth={onRetryHealth}
      hideHealthyBanner={hideHealthyBanner}
    />
  ) : null;

  if (!renderedHealthBanner && !showAnalysis && !showUnverified) {
    return null;
  }

  return (
    <div className="flex flex-col gap-3">
      {renderedHealthBanner}

      {showUnverified && (
        <UnverifiedAuditBanner
          warningBanner={warningBanner}
          analysisState={analysisState}
          retryAuditAvailable={canRetrySemanticAudit}
          retryTerminalError={retryTerminalError}
          onRetryAudit={onRetryAudit}
        />
      )}

      {showAnalysis && (
        <AnalysisStateBanner
          analysisState={analysisState}
          analysisError={analysisError}
          analysisRetryable={analysisRetryable}
          retryAuditAvailable={showUnverified ? canRetrySemanticAudit : false}
          suppressAuditRetryButton={showUnverified && canRetrySemanticAudit}
          onRetryAnalysis={onRetryAnalysis}
          onRetryAudit={onRetryAudit}
        />
      )}
    </div>
  );
}
