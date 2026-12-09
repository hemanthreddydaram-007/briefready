"use client";

import { useMemo } from "react";

import { StatusBadge } from "@/components/badges/StatusBadge";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { ClientQuestion, ImpactDimension } from "@/types/api";

export interface QuestionsPanelProps {
  questions: ClientQuestion[];
}

const IMPACT_LABELS: Record<ImpactDimension, string> = {
  scope: "Scope",
  cost: "Cost",
  dependency: "Dependency",
  risk: "Risk",
  schedule: "Schedule",
  acceptance: "Acceptance",
};

/**
 * Renders client clarification questions sorted by `priority_rank`
 * with clean priority emphasis and restrained impact/linkage metadata.
 */
export function QuestionsPanel({ questions }: QuestionsPanelProps) {
  const sortedQuestions = useMemo(
    () => [...questions].sort((a, b) => a.priority_rank - b.priority_rank),
    [questions],
  );

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-start justify-between gap-3 space-y-0 border-b border-[#E6E8EF]/70 pb-4">
        <div className="min-w-0 flex-1 space-y-1">
          <CardTitle className="text-base font-semibold text-[#171923]">
            Prioritized Questions
          </CardTitle>
          <CardDescription className="text-xs text-[#667085] sm:text-sm">
            Highest-impact unanswered questions to send to the client before committing scope.
          </CardDescription>
        </div>
        <Badge className="shrink-0 border border-[#E6E8EF] bg-[#F7F8FA] font-medium tabular-nums text-[#171923]">
          {sortedQuestions.length}
        </Badge>
      </CardHeader>

      <CardContent className="pt-4">
        {sortedQuestions.length === 0 ? (
          <p className="rounded-[10px] border border-dashed border-[#E6E8EF] bg-[#F7F8FA] px-3 py-2.5 text-xs text-[#667085]">
            No open client questions.
          </p>
        ) : (
          <ol className="space-y-3">
            {sortedQuestions.map((question) => (
              <li
                key={question.id}
                data-question-id={question.id}
                className="rounded-[10px] border border-[#E6E8EF] bg-white p-3.5 text-sm shadow-[0_1px_2px_rgba(23,25,35,0.02)]"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge className="border border-[#5955D9]/25 bg-[#EEF0FC] font-semibold tabular-nums text-[#433FC2]">
                      #{question.priority_rank}
                    </Badge>
                    {question.is_conflict_question && <StatusBadge kind="Conflict" />}
                  </div>

                  {question.impact_areas.length > 0 && (
                    <span className="text-xs text-[#667085]">
                      {question.impact_areas.map((area) => IMPACT_LABELS[area] ?? area).join(" · ")}
                    </span>
                  )}
                </div>

                <p className="mt-2.5 break-words [overflow-wrap:anywhere] leading-relaxed text-[#171923]">
                  {question.question}
                </p>

                {question.related_item_ids.length > 0 && (
                  <p className="mt-2 text-xs text-[#667085]">
                    Related requirements:{" "}
                    <span className="font-mono text-[11px] text-[#171923]">
                      {question.related_item_ids.join(", ")}
                    </span>
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
