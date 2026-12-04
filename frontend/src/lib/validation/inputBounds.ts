import { MAX_INPUT_CODE_POINTS } from "@/types/api";

export type InputBoundsErrorCode = "INPUT_EMPTY" | "INPUT_TOO_LARGE";

export interface InputBoundsValidationResult {
  valid: boolean;
  codePoints: number;
  errorCode: InputBoundsErrorCode | null;
  message: string | null;
}

/**
 * Counts Unicode code points in `text` (not UTF-16 code units or grapheme clusters).
 */
export function countUnicodeCodePoints(text: string): number {
  return [...text].length;
}

/**
 * Validates raw client request text against BriefReady M0 input bounds
 * without normalizing, trimming, or mutating the underlying text.
 */
export function validateInputBounds(text: string): InputBoundsValidationResult {
  const codePoints = countUnicodeCodePoints(text);

  if (text.trim().length === 0) {
    return {
      valid: false,
      codePoints,
      errorCode: "INPUT_EMPTY",
      message: "Please enter a client request before running analysis.",
    };
  }

  if (codePoints > MAX_INPUT_CODE_POINTS) {
    return {
      valid: false,
      codePoints,
      errorCode: "INPUT_TOO_LARGE",
      message: `Input exceeds the ${MAX_INPUT_CODE_POINTS.toLocaleString()} Unicode code point limit (${codePoints.toLocaleString()} entered). Please shorten the request.`,
    };
  }

  return {
    valid: true,
    codePoints,
    errorCode: null,
    message: null,
  };
}
