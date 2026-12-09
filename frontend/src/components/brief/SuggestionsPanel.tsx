"use client";

import { Lightbulb } from "lucide-react";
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
 * Renders advisory suggestions strictly isolated from confirmed scope, brief, and checklist,
 * always labelled "Suggestion — not client-confirmed".
 */
export function SuggestionsPanel({ suggestions }: SuggestionsPanelProps) {
  return (
    <Card
      className="border-dashed border-[#CFD4E2] bg-[#F7F8FA]/80 shadow-none"
      aria-label={SUGGESTION_ISOLATION_LABEL}
    >
      <CardHeader className="flex flex-col gap-2 border-b border-[#E6E8EF]/80 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <Lightbulb className="h-4 w-4 text-[#667085]" aria-hidden="true" />
            <CardTitle className="text-base font-semibold text-[#171923]">Suggestions</CardTitle>
            <StatusBadge kind="Suggestion" />
          </div>
          <CardDescription className="text-xs text-[#667085] sm:text-sm">
            {SUGGESTION_ISOLATION_LABEL}. Advisory options to discuss with the client — never merged
            into confirmed scope or checklist items.
          </CardDescription>
        </div>
        <Badge className="shrink-0 self-start border border-[#E6E8EF] bg-white font-medium tabular-nums text-[#667085]">
          {suggestions.length}
        </Badge>
      </CardHeader>

      <CardContent className="pt-4">
        {suggestions.length === 0 ? (
          <p className="rounded-[10px] border border-dashed border-[#E6E8EF] bg-white px-3 py-2.5 text-xs text-[#667085]">
            No advisory suggestions for this request.
          </p>
        ) : (
          <ul className="space-y-3">
            {suggestions.map((suggestion) => (
              <li
                key={suggestion.id}
                data-suggestion-id={suggestion.id}
                className="rounded-[10px] border border-dashed border-[#D0D5DD] bg-white p-3.5 text-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[#171923]">{suggestion.topic}</span>
                  <StatusBadge kind="Suggestion" />
                </div>

                <p className="mt-1.5 break-words [overflow-wrap:anywhere] text-xs leading-relaxed text-[#667085]">
                  {suggestion.rationale}
                </p>

                {suggestion.options.length > 0 && (
                  <ul className="mt-2.5 flex flex-wrap gap-1.5">
                    {suggestion.options.map((option, index) => (
                      <li
                        key={`${suggestion.id}-opt-${index}`}
                        className="rounded-[8px] border border-[#E6E8EF] bg-[#F7F8FA] px-2.5 py-1 text-xs font-medium text-[#171923]"
                      >
                        {option}
                      </li>
                    ))}
                  </ul>
                )}

                {suggestion.related_item_id && (
                  <p className="mt-2.5 text-xs text-[#667085]">
                    Related requirement:{" "}
                    <span className="font-mono text-[11px] text-[#171923]">
                      {suggestion.related_item_id}
                    </span>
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
