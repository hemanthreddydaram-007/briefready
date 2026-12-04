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
import type { ClientQuestion } from "@/types/api";

export interface QuestionsPanelProps {
  questions: ClientQuestion[];
}

/**
 * Renders client clarification questions sorted by `priority_rank`,
 * highlighting conflict questions and impact dimensions.
 */
export function QuestionsPanel({ questions }: QuestionsPanelProps) {
  const sortedQuestions = useMemo(
    () => [...questions].sort((a, b) => a.priority_rank - b.priority_rank),
    [questions],
  );

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-3 space-y-0">
        <div className="space-y-1">
          <CardTitle>Prioritized Questions</CardTitle>
          <CardDescription>
            Client clarification questions ranked by priority, with conflict questions surfaced
            first.
          </CardDescription>
        </div>
        <Badge className="shrink-0 border border-border bg-muted font-medium tabular-nums text-foreground">
          {sortedQuestions.length}
        </Badge>
      </CardHeader>

      <CardContent>
        {sortedQuestions.length === 0 ? (
          <p className="rounded-md border border-dashed border-border px-3 py-2.5 text-xs text-muted-foreground">
            No open client questions.
          </p>
        ) : (
          <ol className="space-y-2.5">
            {sortedQuestions.map((question) => (
              <li
                key={question.id}
                data-question-id={question.id}
                className="rounded-md border border-border bg-background p-3 text-sm"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge className="border border-border bg-muted font-semibold tabular-nums text-foreground">
                    #{question.priority_rank}
                  </Badge>
                  {question.is_conflict_question && <StatusBadge kind="Conflict" />}
                  {question.impact_areas.map((area) => (
                    <Badge
                      key={area}
                      data-impact-area={area}
                      className="border border-border bg-card font-medium text-muted-foreground"
                    >
                      {area}
                    </Badge>
                  ))}
                </div>

                <p className="mt-2 leading-relaxed text-foreground">{question.question}</p>

                {question.related_item_ids.length > 0 && (
                  <p className="mt-1.5 text-xs text-muted-foreground">
                    Related items: {question.related_item_ids.join(", ")}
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
