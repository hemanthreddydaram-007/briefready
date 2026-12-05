"use client";

import { useState } from "react";
import { FileText, Loader2 } from "lucide-react";
import type { AnalysisConnectionState } from "@/components/states/StatusBanners";
import { Alert } from "@/components/ui/alert";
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
}

const STATUS_HINT_MAP: Record<AnalysisConnectionState, string> = {
  idle: "Two-step AI analysis via POST /api/analyze",
  analyzing: "Running two-step analysis...",
  retrying: "Retrying Call 2 semantic audit...",
  waking: "Waking analysis service...",
  ready: "Analysis complete — raw input preserved",
  error: "Previous attempt failed — raw input preserved",
};

/**
 * Client request input panel with live Unicode code-point counting,
 * M0 bounds validation, and live two-step analysis trigger.
 */
export function RequestInputPanel({
  rawText,
  onChangeRawText,
  onAnalyze,
  analysisState = "idle",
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

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <CardTitle>Client Request Input</CardTitle>
          <CardDescription>
            Paste the raw email, chat thread, or brief notes exactly as received. Text is preserved
            verbatim without trimming or normalization.
          </CardDescription>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={handleLoadSample}
          disabled={isBusy}
          className="shrink-0 self-start"
        >
          <FileText className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
          Try sample request
        </Button>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-4">
        <div className="flex flex-1 flex-col gap-2">
          <label htmlFor="client-request-input" className="text-sm font-medium">
            Raw Client Request
          </label>
          <Textarea
            id="client-request-input"
            value={rawText}
            onChange={(event) => onChangeRawText(event.target.value)}
            onBlur={() => setTouched(true)}
            readOnly={isBusy}
            placeholder="Paste client emails, chat messages, or informal project notes here..."
            rows={12}
            aria-invalid={showValidationError}
            aria-describedby="input-codepoint-counter input-validation-message"
            className={cn(
              "min-h-[260px] flex-1 resize-y font-sans leading-relaxed",
              showValidationError && "border-destructive focus-visible:ring-destructive"
            )}
          />

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span
              id="input-codepoint-counter"
              className={cn(
                "tabular-nums",
                isOversized ? "font-semibold text-destructive" : "text-muted-foreground"
              )}
            >
              {codePoints.toLocaleString()} / {MAX_INPUT_CODE_POINTS.toLocaleString()} Unicode code
              points
            </span>
            <span className="text-muted-foreground">Max HTTP body: 256 KiB</span>
          </div>
        </div>

        {showValidationError && (
          <Alert id="input-validation-message" variant="destructive" className="py-2.5 text-xs">
            {message}
          </Alert>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <span className="text-xs text-muted-foreground">
            {STATUS_HINT_MAP[analysisState]}
          </span>
          <Button
            type="button"
            onClick={handleAnalyzeClick}
            disabled={isAnalyzeDisabled}
            aria-busy={isBusy}
          >
            {isBusy && <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />}
            Analyze Request
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
