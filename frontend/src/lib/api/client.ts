import type { ErrorResponse, HealthResponse } from "@/types/api";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

const DEFAULT_HEALTH_TIMEOUT_MS = 25000;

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

export interface CheckHealthOptions {
  timeoutMs?: number;
  signal?: AbortSignal;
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

function isAbortError(error: unknown): boolean {
  if (error instanceof Error) {
    return error.name === "AbortError";
  }
  return typeof DOMException !== "undefined" && error instanceof DOMException && error.name === "AbortError";
}

function createRequestSignal(
  timeoutMs: number,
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
    controller.abort(new DOMException("Health check timed out.", "AbortError"));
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
 * Checks backend readiness and warms up the service via `GET /health`.
 */
export async function checkHealth(options?: CheckHealthOptions): Promise<HealthResponse> {
  const timeoutMs = options?.timeoutMs ?? DEFAULT_HEALTH_TIMEOUT_MS;
  const { signal, cleanup } = createRequestSignal(timeoutMs, options?.signal);

  try {
    const response = await fetch(`${API_BASE_URL}/health`, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    });

    const payload = await readJsonSafe(response);

    if (!response.ok) {
      const errorResponse = parseErrorResponse(payload);
      const retryable =
        errorResponse?.error.retryable ?? (response.status === 429 || response.status >= 500);
      const message =
        errorResponse?.error.message ?? `Health check failed with HTTP status ${response.status}.`;

      throw new ApiClientError(message, {
        status: response.status,
        errorResponse,
        isNetworkOrTimeout: false,
        retryable,
      });
    }

    if (!isHealthResponse(payload)) {
      throw new ApiClientError("Unexpected health check response from server.", {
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
      isAbortError(error)
        ? "Backend health check timed out or was cancelled."
        : "Unable to reach the analysis service.",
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
