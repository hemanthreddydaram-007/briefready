"use client";

import { AlertTriangle, CheckCircle2, Loader2, RefreshCw } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { HealthConnectionState } from "@/state/useWorkspaceStore";

export interface StatusBannersProps {
  healthState: HealthConnectionState;
  healthError: string | null;
  lastCheckedAt: string | null;
  onRetryHealth: () => void;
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
export function StatusBanners({
  healthState,
  healthError,
  lastCheckedAt,
  onRetryHealth,
}: StatusBannersProps) {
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
