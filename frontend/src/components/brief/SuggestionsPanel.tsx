"use client";

import { StatusBadge } from "@/components/badges/StatusBadge";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { SuggestionItem } from "@/types/api";

const SUGGESTION_ISOLATION_LABEL = "Suggestion \u2014 not client-confirmed";

export interface SuggestionsPanelProps {
  suggestions: SuggestionItem[];
}

/**
 * Renders advisory suggestions strictly isolated from confirmed scope and the checklist,
 * always labelled "Suggestion — not client-confirmed".
 */
export function SuggestionsPanel({ suggestions }: SuggestionsPanelProps) {
  return (
    <Card className="border-dashed bg-muted/20" aria-label={SUGGESTION_ISOLATION_LABEL}>
      <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Suggestions</CardTitle>
            <StatusBadge kind="Suggestion" />
          </div>
          <CardDescription>
            {SUGGESTION_ISOLATION_LABEL}. Advisory options are strictly excluded from confirmed
            scope, the draft brief, and the checklist.
          </CardDescription>
        </div>
        <Badge className="shrink-0 self-start border border-border bg-background font-medium tabular-nums text-muted-foreground">
          {suggestions.length}
        </Badge>
      </CardHeader>

      <CardContent>
        {suggestions.length === 0 ? (
          <p className="rounded-md border border-dashed border-border bg-background px-3 py-2.5 text-xs text-muted-foreground">
            No advisory suggestions for this request.
          </p>
        ) : (
          <ul className="space-y-3">
            {suggestions.map((suggestion) => (
              <li
                key={suggestion.id}
                data-suggestion-id={suggestion.id}
                className="rounded-md border border-dashed border-border bg-background p-3 text-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-foreground">{suggestion.topic}</span>
                  <StatusBadge kind="Suggestion" />
                </div>

                <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                  {suggestion.rationale}
                </p>

                {suggestion.options.length > 0 && (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-foreground">
                    {suggestion.options.map((option, index) => (
                      <li key={`${suggestion.id}-opt-${index}`}>{option}</li>
                    ))}
                  </ul>
                )}

                {suggestion.related_item_id && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    Related requirement: {suggestion.related_item_id}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
