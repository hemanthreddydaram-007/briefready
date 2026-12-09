"use client";

import { useState } from "react";
import { Eraser, FileText, Loader2 } from "lucide-react";
import type { AnalysisConnectionState } from "@/components/states/StatusBanners";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { validateInputBounds } from "@/lib/validation/inputBounds";
import { MAX_INPUT_CODE_POINTS } from "@/types/api";

export const SAMPLE_CLIENT_REQUEST =
  "Build a modern website for my business. It should have a homepage, products page, customer login, online payments and an admin panel. Make it mobile-friendly. I need everything completed as soon as possible.";

/**
 * Populates the input field with the sample request when not busy, without triggering analysis.
 */
export function applySampleRequest(
  isBusy: boolean,
  onChangeRawText: (value: string) => void,
): boolean {
  if (isBusy) {
    return false;
  }
  onChangeRawText(SAMPLE_CLIENT_REQUEST);
  return true;
}

export interface RequestInputPanelProps {
  rawText: string;
  onChangeRawText: (v: string) => void;
  onAnalyze?: () => void | Promise<void>;
  analysisState?: AnalysisConnectionState;
  compact?: boolean;
}

const STATUS_HINT_MAP: Record<AnalysisConnectionState, string> = {
  idle: "Verbatim preservation active — text is sent untrimmed to /api/analyze",
  analyzing: "Running two-step analysis...",
  retrying: "Retrying Call 2 semantic audit...",
  waking: "Waking backend service...",
  ready: "Analysis complete — source text preserved",
  error: "Previous attempt failed — raw input preserved",
};

/**
 * Client request input workspace with live Unicode code-point counting,
 * M0 bounds validation, sample insertion, safe clear control, and live trigger.
 */
export function RequestInputPanel({
  rawText,
  onChangeRawText,
  onAnalyze,
  analysisState = "idle",
  compact = false,
}: RequestInputPanelProps) {
  const [touched, setTouched] = useState(false);

  const validation = validateInputBounds(rawText);
  const { valid, codePoints, errorCode, message } = validation;

  const isOversized = errorCode === "INPUT_TOO_LARGE";
  const showValidationError =
    message !== null && (isOversized || (touched && errorCode === "INPUT_EMPTY"));

  const isBusy =
    analysisState === "analyzing" ||
    analysisState === "retrying" ||
    analysisState === "waking";
  const isAnalyzeDisabled = isBusy || !valid || !onAnalyze;
  const isClearDisabled = isBusy || rawText.length === 0;

  function handleAnalyzeClick() {
    setTouched(true);

    if (!valid || isBusy || !onAnalyze) {
      return;
    }

    void onAnalyze();
  }

  function handleLoadSample() {
    applySampleRequest(isBusy, onChangeRawText);
  }

  function handleClear() {
    if (isClearDisabled) {
      return;
    }
    setTouched(false);
    onChangeRawText("");
  }

  return (
    <Card className="flex flex-col">
      <CardHeader className="flex flex-col gap-3 border-b border-[#E6E8EF]/70 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="text-base font-semibold text-[#171923]">
              Client Request Input
            </CardTitle>
            <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-medium text-[#667085]">
              Verbatim
            </Badge>
          </div>
          <CardDescription className="text-xs leading-relaxed text-[#667085] sm:text-sm">
            Paste the raw email, chat thread, or meeting notes exactly as received. Nothing is
            trimmed or normalized.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleLoadSample}
            disabled={isBusy}
          >
            <FileText className="mr-1.5 h-3.5 w-3.5 text-[#5955D9]" aria-hidden="true" />
            Try sample request
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={handleClear}
            disabled={isClearDisabled}
            aria-label="Clear client request"
          >
            <Eraser className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            Clear
          </Button>
        </div>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-4 pt-4">
        <div className="flex flex-1 flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="client-request-input" className="text-sm font-medium text-[#171923]">
              Raw Client Request
            </label>
            <span className="text-xs text-[#667085]">Max 256 KiB</span>
          </div>

          <Textarea
            id="client-request-input"
            value={rawText}
            onChange={(event) => onChangeRawText(event.target.value)}
            onBlur={() => setTouched(true)}
            readOnly={isBusy}
            placeholder="Paste client emails, chat messages, or informal project notes here..."
            rows={compact ? 6 : 10}
            aria-invalid={showValidationError}
            aria-describedby="input-codepoint-counter input-validation-message"
            className={cn(
              compact ? "min-h-[140px]" : "min-h-[220px]",
              "flex-1 resize-y font-sans leading-relaxed",
              showValidationError &&
                "border-[#C24145] focus-visible:border-[#C24145] focus-visible:ring-[#C24145]/25",
            )}
          />

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span
              id="input-codepoint-counter"
              className={cn(
                "tabular-nums",
                isOversized ? "font-semibold text-[#C24145]" : "text-[#667085]",
              )}
            >
              {codePoints.toLocaleString()} / {MAX_INPUT_CODE_POINTS.toLocaleString()} Unicode code
              points
            </span>
            <span className="text-[#667085]">{STATUS_HINT_MAP[analysisState]}</span>
          </div>
        </div>

        {showValidationError && (
          <Alert id="input-validation-message" variant="destructive" className="py-2.5 text-xs">
            {message}
          </Alert>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E6E8EF]/70 pt-3.5">
          <p className="text-xs text-[#667085]">
            {rawText.trim().length === 0
              ? "Paste text above or load the sample request to enable analysis."
              : "Confirmed scope requires verbatim evidence + passing semantic audit."}
          </p>
          <Button
            type="button"
            onClick={handleAnalyzeClick}
            disabled={isAnalyzeDisabled}
            aria-busy={isBusy}
            className="w-full sm:w-auto"
          >
            {isBusy ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                Analyzing...
              </>
            ) : (
              "Analyze Request"
            )}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
