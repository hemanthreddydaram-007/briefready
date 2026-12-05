import type {
  AnalyzeResponse,
  ErrorResponse,
  HealthResponse,
  RetrySnapshotEnvelope,
} from "@/types/api";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

const DEFAULT_HEALTH_TIMEOUT_MS = 60000;
export const DEFAULT_ANALYZE_TIMEOUT_MS = 45000;

export interface ApiClientErrorOptions {
  status: number;
  errorResponse?: ErrorResponse | null;
  isNetworkOrTimeout?: boolean;
  retryable?: boolean;
  cause?: unknown;
}

/**
 * Typed error thrown by the BriefReady API client for HTTP, payload, timeout, and network failures.
 */
export class ApiClientError extends Error {
  public readonly status: number;
  public readonly errorResponse: ErrorResponse | null;
  public readonly isNetworkOrTimeout: boolean;
  public readonly retryable: boolean;

  constructor(message: string, options: ApiClientErrorOptions) {
    super(message, options.cause !== undefined ? { cause: options.cause } : undefined);
    this.name = "ApiClientError";
    this.status = options.status;
    this.errorResponse = options.errorResponse ?? null;
    this.isNetworkOrTimeout = options.isNetworkOrTimeout ?? false;
    this.retryable = options.retryable ?? false;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

export interface RequestOptions {
  timeoutMs?: number;
  signal?: AbortSignal;
}

export type CheckHealthOptions = RequestOptions;
export type AnalyzeRequestOptions = RequestOptions;

interface JsonRequestConfig<T> {
  path: string;
  method: "GET" | "POST";
  body?: unknown;
  timeoutMs: number;
  externalSignal?: AbortSignal;
  actionLabel: string;
  timeoutReason: string;
  abortedMessage: string;
  networkMessage: string;
  unexpectedPayloadMessage: string;
  validatePayload: (payload: unknown) => payload is T;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseErrorResponse(payload: unknown): ErrorResponse | null {
  if (!isRecord(payload) || typeof payload.request_id !== "string" || !isRecord(payload.error)) {
    return null;
  }

  const { error } = payload;
  if (
    typeof error.code !== "string" ||
    typeof error.message !== "string" ||
    typeof error.retryable !== "boolean"
  ) {
    return null;
  }

  return payload as unknown as ErrorResponse;
}

function isHealthResponse(payload: unknown): payload is HealthResponse {
  return isRecord(payload) && payload.status === "ok";
}

function isAnalyzeResponse(payload: unknown): payload is AnalyzeResponse {
  if (!isRecord(payload)) {
    return false;
  }

  return (
    typeof payload.request_id === "string" &&
    typeof payload.project_type_detected === "string" &&
    (payload.audit_status === "verified" || payload.audit_status === "unavailable") &&
    typeof payload.retry_audit_available === "boolean" &&
    Array.isArray(payload.items) &&
    Array.isArray(payload.suggestions) &&
    Array.isArray(payload.questions) &&
    isRecord(payload.brief) &&
    Array.isArray(payload.brief.confirmed_entries) &&
    Array.isArray(payload.brief.unverified_entries) &&
    Array.isArray(payload.brief.to_be_confirmed_entries) &&
    Array.isArray(payload.brief.checklist) &&
    isRecord(payload.meta)
  );
}

function isAbortError(error: unknown): boolean {
  if (error instanceof Error) {
    return error.name === "AbortError";
  }
  return typeof DOMException !== "undefined" && error instanceof DOMException && error.name === "AbortError";
}

function createRequestSignal(
  timeoutMs: number,
  timeoutReason: string,
  externalSignal?: AbortSignal,
): { signal: AbortSignal; cleanup: () => void } {
  const controller = new AbortController();

  const onExternalAbort = (): void => {
    controller.abort(externalSignal?.reason);
  };

  if (externalSignal?.aborted) {
    controller.abort(externalSignal.reason);
  } else if (externalSignal) {
    externalSignal.addEventListener("abort", onExternalAbort, { once: true });
  }

  const timeoutId = setTimeout(() => {
    controller.abort(new DOMException(timeoutReason, "AbortError"));
  }, Math.max(0, timeoutMs));

  const cleanup = (): void => {
    clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", onExternalAbort);
    }
  };

  return { signal: controller.signal, cleanup };
}

async function readJsonSafe(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/**
 * Executes a JSON HTTP request with unified timeout, abort, and ErrorResponse handling.
 */
async function executeJsonRequest<T>(config: JsonRequestConfig<T>): Promise<T> {
  const { signal, cleanup } = createRequestSignal(
    config.timeoutMs,
    config.timeoutReason,
    config.externalSignal,
  );

  try {
    const headers: Record<string, string> = { Accept: "application/json" };
    const init: RequestInit = {
      method: config.method,
      headers,
      signal,
    };

    if (config.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(config.body);
    }

    const response = await fetch(`${API_BASE_URL}${config.path}`, init);
    const payload = await readJsonSafe(response);

    if (!response.ok) {
      const errorResponse = parseErrorResponse(payload);
      const retryable =
        errorResponse?.error.retryable ?? (response.status === 429 || response.status >= 500);
      const message =
        errorResponse?.error.message ??
        `${config.actionLabel} failed with HTTP status ${response.status}.`;

      throw new ApiClientError(message, {
        status: response.status,
        errorResponse,
        isNetworkOrTimeout: false,
        retryable,
      });
    }

    if (!config.validatePayload(payload)) {
      throw new ApiClientError(config.unexpectedPayloadMessage, {
        status: response.status,
        errorResponse: null,
        isNetworkOrTimeout: false,
        retryable: false,
      });
    }

    return payload;
  } catch (error: unknown) {
    if (error instanceof ApiClientError) {
      throw error;
    }

    throw new ApiClientError(
      isAbortError(error) ? config.abortedMessage : config.networkMessage,
      {
        status: 0,
        errorResponse: null,
        isNetworkOrTimeout: true,
        retryable: true,
        cause: error,
      },
    );
  } finally {
    cleanup();
  }
}

/**
 * Checks backend readiness and warms up the service via `GET /health`.
 */
export async function checkHealth(options?: CheckHealthOptions): Promise<HealthResponse> {
  return executeJsonRequest<HealthResponse>({
    path: "/health",
    method: "GET",
    timeoutMs: options?.timeoutMs ?? DEFAULT_HEALTH_TIMEOUT_MS,
    externalSignal: options?.signal,
    actionLabel: "Health check",
    timeoutReason: "Health check timed out.",
    abortedMessage: "Backend health check timed out or was cancelled.",
    networkMessage: "Unable to reach the analysis service.",
    unexpectedPayloadMessage: "Unexpected health check response from server.",
    validatePayload: isHealthResponse,
  });
}

/**
 * Submits raw client request text to `POST /api/analyze` without trimming or normalization.
 */
export async function analyzeRequest(
  rawText: string,
  options?: AnalyzeRequestOptions,
): Promise<AnalyzeResponse> {
  return executeJsonRequest<AnalyzeResponse>({
    path: "/api/analyze",
    method: "POST",
    body: { raw_text: rawText },
    timeoutMs: options?.timeoutMs ?? DEFAULT_ANALYZE_TIMEOUT_MS,
    externalSignal: options?.signal,
    actionLabel: "Analysis request",
    timeoutReason: "Analysis request timed out.",
    abortedMessage: "Analysis request timed out or was cancelled.",
    networkMessage: "Unable to reach the analysis service.",
    unexpectedPayloadMessage: "Unexpected analysis response from server.",
    validatePayload: isAnalyzeResponse,
  });
}

/**
 * Retries Call 2 semantic audit via `POST /api/analyze/retry-audit` using the signed snapshot.
 */
export async function retryAudit(
  rawText: string,
  retrySnapshot: RetrySnapshotEnvelope,
  options?: AnalyzeRequestOptions,
): Promise<AnalyzeResponse> {
  return executeJsonRequest<AnalyzeResponse>({
    path: "/api/analyze/retry-audit",
    method: "POST",
    body: { raw_text: rawText, retry_snapshot: retrySnapshot },
    timeoutMs: options?.timeoutMs ?? DEFAULT_ANALYZE_TIMEOUT_MS,
    externalSignal: options?.signal,
    actionLabel: "Semantic audit retry",
    timeoutReason: "Semantic audit retry timed out.",
    abortedMessage: "Semantic audit retry timed out or was cancelled.",
    networkMessage: "Unable to reach the analysis service.",
    unexpectedPayloadMessage: "Unexpected retry audit response from server.",
    validatePayload: isAnalyzeResponse,
  });
}
