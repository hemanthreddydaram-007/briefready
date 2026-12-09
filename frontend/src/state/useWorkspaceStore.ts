"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiClientError, analyzeRequest, checkHealth, retryAudit } from "@/lib/api/client";
import { validateInputBounds } from "@/lib/validation/inputBounds";
import type {
  AnalyzeResponse,
  ClientBriefEditState,
  PrimaryStatus,
  RequirementItem,
} from "@/types/api";

const HEALTH_WAKING_THRESHOLD_MS = 2000;
const ANALYZE_WAKING_THRESHOLD_MS = 2500;
const FREELANCER_REVIEW_BADGE = "Freelancer-reviewed \u2014 client confirmation pending." as const;

export type HealthConnectionState = "idle" | "checking" | "waking" | "connected" | "error";
export type AnalysisState = "idle" | "analyzing" | "retrying" | "waking" | "ready" | "error";

export interface WorkspaceStore {
  rawText: string;
  setRawText: (value: string) => void;
  healthState: HealthConnectionState;
  healthError: string | null;
  lastCheckedAt: string | null;
  checkBackendHealth: () => Promise<void>;
  analysisState: AnalysisState;
  analysisError: string | null;
  analysisRetryable: boolean;
  retryTerminalError: string | null;
  analysisResult: AnalyzeResponse | null;
  editsByItemId: Record<string, ClientBriefEditState>;
  checklistCheckedByItemId: Record<string, boolean>;
  runAnalysis: () => Promise<void>;
  runRetryAudit: () => Promise<void>;
  updateBriefEdit: (itemId: string, editedText: string) => void;
  resetBriefEdit: (itemId: string) => void;
  toggleChecklistItem: (itemId: string) => void;
}

function toUserSafeHealthError(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.isNetworkOrTimeout) {
      return "Unable to reach the analysis service. Please try again in a moment.";
    }
    if (error.errorResponse?.error.message) {
      return error.errorResponse.error.message;
    }
    return "The analysis service is currently unavailable. Please retry.";
  }

  return "Unable to verify backend health. Please try again.";
}

function toUserSafeAnalysisError(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.isNetworkOrTimeout) {
      return "Unable to reach the analysis service. Your input and edits are preserved; please retry.";
    }
    if (error.errorResponse?.error.message) {
      return error.errorResponse.error.message;
    }
    return "Analysis request failed. Your input and edits are preserved; please retry.";
  }

  return "Analysis failed unexpectedly. Your input and edits are preserved.";
}

export interface RetryAuditErrorResolution {
  isTerminal: boolean;
  retryable: boolean;
  message: string;
}

/**
 * Classifies a failed Call 2 audit retry error, marking 410 SNAPSHOT_EXPIRED and
 * 400 INVALID_RETRY_SNAPSHOT as terminal and guiding the user to run a fresh analysis.
 */
export function resolveRetryAuditError(error: unknown): RetryAuditErrorResolution {
  if (error instanceof ApiClientError) {
    const code = error.errorResponse?.error.code;
    if (error.status === 410 || code === "SNAPSHOT_EXPIRED") {
      return {
        isTerminal: true,
        retryable: false,
        message:
          "The semantic audit retry window has expired (410 SNAPSHOT_EXPIRED). Your draft and edits remain preserved; please run a fresh analysis.",
      };
    }
    if (error.status === 400 || code === "INVALID_RETRY_SNAPSHOT") {
      return {
        isTerminal: true,
        retryable: false,
        message:
          "The retry snapshot is invalid or no longer matches this request (400 INVALID_RETRY_SNAPSHOT). Your draft and edits remain preserved; please run a fresh analysis.",
      };
    }

    return {
      isTerminal: false,
      retryable: error.retryable,
      message: toUserSafeAnalysisError(error),
    };
  }

  return {
    isTerminal: false,
    retryable: false,
    message: toUserSafeAnalysisError(error),
  };
}

export function mergeBriefEditsOnRetry(
  existingEdits: Record<string, ClientBriefEditState>,
  nextItems: RequirementItem[],
): Record<string, ClientBriefEditState> {
  const statusByItemId = new Map<string, PrimaryStatus>();
  for (const item of nextItems) {
    statusByItemId.set(item.id, item.status);
  }

  const merged: Record<string, ClientBriefEditState> = {};
  for (const [itemId, editState] of Object.entries(existingEdits)) {
    const nextStatus = statusByItemId.get(itemId);
    merged[itemId] = {
      ...editState,
      original_status: nextStatus ?? editState.original_status,
      review_badge: editState.is_freelancer_edited
        ? (editState.review_badge ?? FREELANCER_REVIEW_BADGE)
        : editState.review_badge,
    };
  }

  return merged;
}

/**
 * Manages BriefReady workspace input, backend health/cold-start state,
 * AI analysis/retry-audit execution, non-destructive brief edits, and checklist toggles.
 */
export function useWorkspaceStore(): WorkspaceStore {
  const [rawText, setRawTextState] = useState<string>("");
  const [healthState, setHealthState] = useState<HealthConnectionState>("idle");
  const [healthError, setHealthError] = useState<string | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);

  const [analysisState, setAnalysisState] = useState<AnalysisState>("idle");
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisRetryable, setAnalysisRetryable] = useState<boolean>(false);
  const [retryTerminalError, setRetryTerminalError] = useState<string | null>(null);
  const [analysisResult, setAnalysisResult] = useState<AnalyzeResponse | null>(null);
  const [editsByItemId, setEditsByItemId] = useState<Record<string, ClientBriefEditState>>({});
  const [checklistCheckedByItemId, setChecklistCheckedByItemId] = useState<Record<string, boolean>>(
    {},
  );

  const rawTextRef = useRef<string>(rawText);
  rawTextRef.current = rawText;

  const analysisResultRef = useRef<AnalyzeResponse | null>(analysisResult);
  analysisResultRef.current = analysisResult;

  const retryTerminalErrorRef = useRef<string | null>(retryTerminalError);
  retryTerminalErrorRef.current = retryTerminalError;

  const activeHealthRequestRef = useRef<number>(0);
  const healthAbortControllerRef = useRef<AbortController | null>(null);
  const healthWakingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const activeAnalysisRequestRef = useRef<number>(0);
  const analysisAbortControllerRef = useRef<AbortController | null>(null);
  const analysisWakingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const setRawText = useCallback((value: string): void => {
    rawTextRef.current = value;
    setRawTextState(value);
  }, []);

  const clearPendingHealthTimers = useCallback((): void => {
    if (healthWakingTimerRef.current !== null) {
      clearTimeout(healthWakingTimerRef.current);
      healthWakingTimerRef.current = null;
    }
    if (healthAbortControllerRef.current !== null) {
      healthAbortControllerRef.current.abort();
      healthAbortControllerRef.current = null;
    }
  }, []);

  const clearPendingAnalysisTimers = useCallback((): void => {
    if (analysisWakingTimerRef.current !== null) {
      clearTimeout(analysisWakingTimerRef.current);
      analysisWakingTimerRef.current = null;
    }
    if (analysisAbortControllerRef.current !== null) {
      analysisAbortControllerRef.current.abort();
      analysisAbortControllerRef.current = null;
    }
  }, []);

  const checkBackendHealth = useCallback(async (): Promise<void> => {
    clearPendingHealthTimers();

    const requestId = activeHealthRequestRef.current + 1;
    activeHealthRequestRef.current = requestId;

    const controller = new AbortController();
    healthAbortControllerRef.current = controller;

    setHealthState("checking");
    setHealthError(null);

    healthWakingTimerRef.current = setTimeout(() => {
      if (activeHealthRequestRef.current !== requestId) {
        return;
      }
      setHealthState((prev) => (prev === "checking" ? "waking" : prev));
    }, HEALTH_WAKING_THRESHOLD_MS);

    try {
      await checkHealth({ signal: controller.signal });
      if (activeHealthRequestRef.current !== requestId) {
        return;
      }
      setHealthState("connected");
      setHealthError(null);
      setLastCheckedAt(new Date().toISOString());
    } catch (error: unknown) {
      if (activeHealthRequestRef.current !== requestId) {
        return;
      }
      setHealthState("error");
      setHealthError(toUserSafeHealthError(error));
    } finally {
      if (activeHealthRequestRef.current === requestId) {
        if (healthWakingTimerRef.current !== null) {
          clearTimeout(healthWakingTimerRef.current);
          healthWakingTimerRef.current = null;
        }
        if (healthAbortControllerRef.current === controller) {
          healthAbortControllerRef.current = null;
        }
      }
    }
  }, [clearPendingHealthTimers]);

  const runAnalysis = useCallback(async (): Promise<void> => {
    const currentRawText = rawTextRef.current;
    const validation = validateInputBounds(currentRawText);
    if (!validation.valid) {
      setAnalysisState("error");
      setAnalysisError(validation.message ?? "Please enter a valid client request.");
      setAnalysisRetryable(false);
      return;
    }

    clearPendingAnalysisTimers();

    const requestId = activeAnalysisRequestRef.current + 1;
    activeAnalysisRequestRef.current = requestId;

    const controller = new AbortController();
    analysisAbortControllerRef.current = controller;

    setAnalysisState("analyzing");
    setAnalysisError(null);
    setAnalysisRetryable(false);
    setRetryTerminalError(null);

    analysisWakingTimerRef.current = setTimeout(() => {
      if (activeAnalysisRequestRef.current !== requestId) {
        return;
      }
      setAnalysisState((prev) => (prev === "analyzing" ? "waking" : prev));
    }, ANALYZE_WAKING_THRESHOLD_MS);

    try {
      const response = await analyzeRequest(currentRawText, { signal: controller.signal });
      if (activeAnalysisRequestRef.current !== requestId) {
        return;
      }

      setAnalysisResult(response);
      setEditsByItemId({});
      setChecklistCheckedByItemId({});
      setAnalysisState("ready");
      setAnalysisError(null);
      setAnalysisRetryable(false);
    } catch (error: unknown) {
      if (activeAnalysisRequestRef.current !== requestId) {
        return;
      }
      setAnalysisState("error");
      setAnalysisError(toUserSafeAnalysisError(error));
      setAnalysisRetryable(error instanceof ApiClientError ? error.retryable : false);
    } finally {
      if (activeAnalysisRequestRef.current === requestId) {
        if (analysisWakingTimerRef.current !== null) {
          clearTimeout(analysisWakingTimerRef.current);
          analysisWakingTimerRef.current = null;
        }
        if (analysisAbortControllerRef.current === controller) {
          analysisAbortControllerRef.current = null;
        }
      }
    }
  }, [clearPendingAnalysisTimers]);

  const runRetryAudit = useCallback(async (): Promise<void> => {
    const currentResult = analysisResultRef.current;
    const retrySnapshot = currentResult?.retry_snapshot ?? null;

    if (retryTerminalErrorRef.current !== null) {
      setAnalysisState("error");
      setAnalysisError(retryTerminalErrorRef.current);
      setAnalysisRetryable(false);
      return;
    }

    if (!retrySnapshot) {
      setAnalysisState("error");
      setAnalysisError("No retry snapshot is available to re-run semantic audit.");
      setAnalysisRetryable(false);
      return;
    }

    clearPendingAnalysisTimers();

    const requestId = activeAnalysisRequestRef.current + 1;
    activeAnalysisRequestRef.current = requestId;

    const controller = new AbortController();
    analysisAbortControllerRef.current = controller;

    setAnalysisState("retrying");
    setAnalysisError(null);
    setAnalysisRetryable(false);

    try {
      const response = await retryAudit(rawTextRef.current, retrySnapshot, {
        signal: controller.signal,
      });
      if (activeAnalysisRequestRef.current !== requestId) {
        return;
      }

      setAnalysisResult(response);
      setEditsByItemId((prev) => mergeBriefEditsOnRetry(prev, response.items));
      setAnalysisState("ready");
      setAnalysisError(null);
      setAnalysisRetryable(false);
      setRetryTerminalError(null);
    } catch (error: unknown) {
      if (activeAnalysisRequestRef.current !== requestId) {
        return;
      }
      const resolved = resolveRetryAuditError(error);
      setAnalysisState("error");
      setAnalysisError(resolved.message);
      setAnalysisRetryable(resolved.retryable);
      if (resolved.isTerminal) {
        setRetryTerminalError(resolved.message);
      }
    } finally {
      if (activeAnalysisRequestRef.current === requestId) {
        if (analysisAbortControllerRef.current === controller) {
          analysisAbortControllerRef.current = null;
        }
      }
    }
  }, [clearPendingAnalysisTimers]);

  const updateBriefEdit = useCallback((itemId: string, editedText: string): void => {
    const matchedItem = analysisResultRef.current?.items.find((item) => item.id === itemId);

    setEditsByItemId((prev) => {
      const originalStatus: PrimaryStatus =
        matchedItem?.status ?? prev[itemId]?.original_status ?? "Unclear";

      return {
        ...prev,
        [itemId]: {
          item_id: itemId,
          original_status: originalStatus,
          edited_text: editedText,
          is_freelancer_edited: true,
          review_badge: FREELANCER_REVIEW_BADGE,
        },
      };
    });
  }, []);

  const resetBriefEdit = useCallback((itemId: string): void => {
    setEditsByItemId((prev) => {
      if (!(itemId in prev)) {
        return prev;
      }
      const next = { ...prev };
      delete next[itemId];
      return next;
    });
  }, []);

  const toggleChecklistItem = useCallback((itemId: string): void => {
    setChecklistCheckedByItemId((prev) => ({
      ...prev,
      [itemId]: !prev[itemId],
    }));
  }, []);

  useEffect(() => {
    void checkBackendHealth();

    return () => {
      activeHealthRequestRef.current += 1;
      activeAnalysisRequestRef.current += 1;
      clearPendingHealthTimers();
      clearPendingAnalysisTimers();
    };
  }, [checkBackendHealth, clearPendingAnalysisTimers, clearPendingHealthTimers]);

  return {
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
  };
}
