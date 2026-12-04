"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiClientError, checkHealth } from "@/lib/api/client";

const WAKING_THRESHOLD_MS = 2000;

export type HealthConnectionState = "idle" | "checking" | "waking" | "connected" | "error";

export interface WorkspaceStore {
  rawText: string;
  setRawText: (value: string) => void;
  healthState: HealthConnectionState;
  healthError: string | null;
  lastCheckedAt: string | null;
  checkBackendHealth: () => Promise<void>;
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

/**
 * Manages M1 workspace input and backend health/cold-start connection state.
 */
export function useWorkspaceStore(): WorkspaceStore {
  const [rawText, setRawText] = useState<string>("");
  const [healthState, setHealthState] = useState<HealthConnectionState>("idle");
  const [healthError, setHealthError] = useState<string | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);

  const activeRequestRef = useRef<number>(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const wakingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearPendingHealthTimers = useCallback((): void => {
    if (wakingTimerRef.current !== null) {
      clearTimeout(wakingTimerRef.current);
      wakingTimerRef.current = null;
    }
    if (abortControllerRef.current !== null) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
  }, []);

  const checkBackendHealth = useCallback(async (): Promise<void> => {
    clearPendingHealthTimers();

    const requestId = activeRequestRef.current + 1;
    activeRequestRef.current = requestId;

    const controller = new AbortController();
    abortControllerRef.current = controller;

    setHealthState("checking");
    setHealthError(null);

    wakingTimerRef.current = setTimeout(() => {
      if (activeRequestRef.current !== requestId) {
        return;
      }
      setHealthState((prev) => (prev === "checking" ? "waking" : prev));
    }, WAKING_THRESHOLD_MS);

    try {
      await checkHealth({ signal: controller.signal });
      if (activeRequestRef.current !== requestId) {
        return;
      }
      setHealthState("connected");
      setHealthError(null);
      setLastCheckedAt(new Date().toISOString());
    } catch (error: unknown) {
      if (activeRequestRef.current !== requestId) {
        return;
      }
      setHealthState("error");
      setHealthError(toUserSafeHealthError(error));
    } finally {
      if (activeRequestRef.current === requestId) {
        if (wakingTimerRef.current !== null) {
          clearTimeout(wakingTimerRef.current);
          wakingTimerRef.current = null;
        }
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
      }
    }
  }, [clearPendingHealthTimers]);

  useEffect(() => {
    void checkBackendHealth();

    return () => {
      activeRequestRef.current += 1;
      clearPendingHealthTimers();
    };
  }, [checkBackendHealth, clearPendingHealthTimers]);

  return {
    rawText,
    setRawText,
    healthState,
    healthError,
    lastCheckedAt,
    checkBackendHealth,
  };
}
