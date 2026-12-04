"use client";

import { useState } from "react";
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
import { validateInputBounds } from "@/lib/validation/inputBounds";
import { cn } from "@/lib/utils";
import { MAX_INPUT_CODE_POINTS } from "@/types/api";

export interface RequestInputPanelProps {
  rawText: string;
  onChangeRawText: (v: string) => void;
}

/**
 * Client request input panel with live Unicode code-point counting,
 * M0 bounds validation, and an M1-guarded analyze action.
 */
export function RequestInputPanel({
  rawText,
  onChangeRawText,
}: RequestInputPanelProps) {
  const [touched, setTouched] = useState(false);
  const [m1GuardMessage, setM1GuardMessage] = useState<string | null>(null);

  const validation = validateInputBounds(rawText);
  const { valid, codePoints, errorCode, message } = validation;

  const isOversized = errorCode === "INPUT_TOO_LARGE";
  const showValidationError =
    message !== null && (isOversized || (touched && errorCode === "INPUT_EMPTY"));

  function handleTextChange(nextValue: string) {
    onChangeRawText(nextValue);
    if (m1GuardMessage) {
      setM1GuardMessage(null);
    }
  }

  function handleAnalyzeClick() {
    setTouched(true);

    if (!valid) {
      setM1GuardMessage(null);
      return;
    }

    setM1GuardMessage(
      `Input validated locally (${codePoints.toLocaleString()} Unicode code points). Live AI analysis via POST /api/analyze unlocks in Milestone 2; your text remains preserved.`
    );
  }

  return (
    <Card className="flex h-full flex-col">
      <CardHeader>
        <CardTitle>Client Request Input</CardTitle>
        <CardDescription>
          Paste the raw email, chat thread, or brief notes exactly as received. Text is preserved
          verbatim without trimming or normalization.
        </CardDescription>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-4">
        <div className="flex flex-1 flex-col gap-2">
          <label htmlFor="client-request-input" className="text-sm font-medium">
            Raw Client Request
          </label>
          <Textarea
            id="client-request-input"
            value={rawText}
            onChange={(event) => handleTextChange(event.target.value)}
            onBlur={() => setTouched(true)}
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

        {m1GuardMessage && !showValidationError && (
          <Alert variant="default" className="py-2.5 text-xs">
            {m1GuardMessage}
          </Alert>
        )}

        <div className="flex items-center justify-between gap-3 pt-1">
          <span className="text-xs text-muted-foreground">
            M1 foundation guard: local bounds check only
          </span>
          <Button type="button" onClick={handleAnalyzeClick}>
            Analyze Request (M2)
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
