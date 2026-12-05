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
}: Pick<
  StatusBannersProps,
  "healthState" | "healthError" | "lastCheckedAt" | "onRetryHealth"
>) {
  const formattedTime = formatLastChecked(lastCheckedAt);

  if (healthState === "waking") {
    return (
      <Alert variant="warning" className="flex items-start gap-3">
        <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-medium">Waking analysis service...</p>
          <p className="text-xs text-amber-900/90">
            Waiting for the backend health check (<code>GET /health</code>) to respond. Your pasted
            request remains safely in this browser.
          </p>
        </div>
      </Alert>
    );
  }

  if (healthState === "checking") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-2 rounded-md border border-border bg-muted/40 px-3 py-2 text-xs text-muted-foreground"
      >
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        <span>Checking backend availability via GET /health...</span>
      </div>
    );
  }

  if (healthState === "connected") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-card px-3 py-2 text-xs"
      >
        <div className="flex items-center gap-2">
          <Badge className="border border-emerald-700/30 bg-emerald-50 font-medium text-emerald-900">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            GET /health OK
          </Badge>
          <span className="text-muted-foreground">Backend service reachable</span>
        </div>
        {formattedTime && (
          <span className="text-muted-foreground">Last checked: {formattedTime}</span>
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
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-medium">Backend health check unavailable</p>
            <p className="text-xs text-red-900/90">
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
          className="shrink-0 border-red-900/30 bg-white text-red-950 hover:bg-red-100"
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
 * Renders loading, cold-start waking, and error banners for AI analysis and Call 2 audit retries.
 */
function AnalysisStateBanner({
  analysisState,
  analysisError,
  analysisRetryable,
  retryAuditAvailable,
  onRetryAnalysis,
  onRetryAudit,
}: {
  analysisState: AnalysisConnectionState;
  analysisError: string | null;
  analysisRetryable: boolean;
  retryAuditAvailable: boolean;
  onRetryAnalysis?: () => void;
  onRetryAudit?: () => void;
}) {
  if (analysisState === "analyzing" || analysisState === "retrying") {
    const isRetrying = analysisState === "retrying";
    return (
      <Alert variant="default" role="status" aria-live="polite" className="flex items-start gap-3">
        <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-medium">
            {isRetrying ? "Retrying Call 2 semantic audit..." : "Running two-step analysis..."}
          </p>
          <p className="text-xs text-muted-foreground">
            {isRetrying
              ? "Re-verifying your signed snapshot and running Call 2 semantic audit only. Your input and edits remain preserved."
              : "Extracting requirements (Call 1), verifying exact quotes, and running semantic audit (Call 2). Your pasted request remains preserved."}
          </p>
        </div>
      </Alert>
    );
  }

  if (analysisState === "waking") {
    return (
      <Alert variant="warning" role="status" aria-live="polite" className="flex items-start gap-3">
        <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-medium">Waking analysis service...</p>
          <p className="text-xs text-amber-900/90">
            The backend is starting up. Your pasted request and any local edits remain intact in
            this browser.
          </p>
        </div>
      </Alert>
    );
  }

  if (analysisState === "error") {
    const canRetryAudit = retryAuditAvailable && Boolean(onRetryAudit);
    const retryHandler = canRetryAudit ? onRetryAudit : onRetryAnalysis;
    const retryLabel = canRetryAudit ? "Retry Semantic Audit" : "Retry Analysis";

    return (
      <Alert
        variant="destructive"
        className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-medium">Analysis could not be completed</p>
            <p className="text-xs text-red-900/90">
              {analysisError ??
                "The analysis service encountered an error. Your pasted request and edits are preserved."}
            </p>
          </div>
        </div>
        {analysisRetryable && retryHandler && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={retryHandler}
            className="shrink-0 border-red-900/30 bg-white text-red-950 hover:bg-red-100"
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
      className="flex flex-col gap-3 border-2 border-amber-700/60 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-bold tracking-tight text-amber-950">{bannerTitle}</p>
          <p className="text-xs text-amber-900/90">
            Call 1 candidate extraction succeeded, but Call 2 semantic audit could not complete.
            Candidate Confirmed items were downgraded to Unclear with Needs human review until the
            semantic audit succeeds.
          </p>
          {retryTerminalError && (
            <p className="text-xs font-semibold text-red-900" role="note">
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
        className="shrink-0 border-amber-900/40 bg-white font-semibold text-amber-950 hover:bg-amber-100"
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

  if (!showHealth && !showAnalysis && !showUnverified) {
    return null;
  }

  return (
    <div className="flex flex-col gap-3">
      {showHealth && (
        <HealthStatusBanner
          healthState={healthState}
          healthError={healthError}
          lastCheckedAt={lastCheckedAt}
          onRetryHealth={onRetryHealth}
        />
      )}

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
          onRetryAnalysis={onRetryAnalysis}
          onRetryAudit={onRetryAudit}
        />
      )}
    </div>
  );
}
