import {
  UNVERIFIED_BANNER_TEXT,
  type AnalyzeResponse,
  type BriefEntry,
  type ChecklistEntry,
  type ClientBriefEditState,
  type ClientQuestion,
} from "@/types/api";

export const FREELANCER_REVIEW_LABEL = "Freelancer-reviewed \u2014 client confirmation pending.";

/**
 * Returns the freelancer's edited text when an entry has been edited, falling back to
 * the original AI text without mutating the underlying analysis payload.
 */
export function getEffectiveItemText(
  defaultText: string,
  edit: ClientBriefEditState | undefined,
): string {
  if (edit?.is_freelancer_edited) {
    return edit.edited_text;
  }
  return defaultText;
}

function formatBriefEntryLine(
  entry: BriefEntry,
  editsByItemId: Record<string, ClientBriefEditState>,
): string {
  const edit = editsByItemId[entry.item_id];
  const isEdited = Boolean(edit?.is_freelancer_edited);
  const text = getEffectiveItemText(entry.text, edit);

  const annotations: string[] = [];
  if (entry.marker) {
    annotations.push(`[${entry.marker}]`);
  }
  if (isEdited) {
    annotations.push(`[${edit?.review_badge ?? FREELANCER_REVIEW_LABEL}]`);
  }
  if (entry.source_phrase) {
    annotations.push(`(source: "${entry.source_phrase}")`);
  }

  return annotations.length > 0 ? `- ${text} ${annotations.join(" ")}` : `- ${text}`;
}

function formatBriefSection(
  heading: string,
  entries: BriefEntry[],
  editsByItemId: Record<string, ClientBriefEditState>,
): string[] {
  const lines = [heading];
  if (entries.length === 0) {
    lines.push("- None");
    return lines;
  }

  for (const entry of entries) {
    lines.push(formatBriefEntryLine(entry, editsByItemId));
  }
  return lines;
}

function formatChecklistLine(
  entry: ChecklistEntry,
  editsByItemId: Record<string, ClientBriefEditState>,
  checklistCheckedByItemId: Record<string, boolean>,
): string {
  const checkedMark = checklistCheckedByItemId[entry.item_id] ? "[x]" : "[ ]";
  const edit = editsByItemId[entry.item_id];
  const label = getEffectiveItemText(entry.label, edit);
  const reviewTag = edit?.is_freelancer_edited
    ? ` [${edit.review_badge ?? FREELANCER_REVIEW_LABEL}]`
    : "";

  return `- ${checkedMark} ${label} [${entry.state}]${reviewTag}`;
}

function formatQuestionLine(question: ClientQuestion): string {
  const conflictPrefix = question.is_conflict_question ? "[Conflict] " : "";
  const impactSuffix =
    question.impact_areas.length > 0 ? ` [${question.impact_areas.join(", ")}]` : "";

  return `${question.priority_rank}. ${conflictPrefix}${question.question}${impactSuffix}`;
}

/**
 * Formats the BriefReady draft brief, checklist, and prioritized questions as plain text
 * for clipboard export. Advisory suggestions are strictly excluded from scope and checklist.
 */
export function formatBriefForClipboard(
  result: AnalyzeResponse,
  editsByItemId: Record<string, ClientBriefEditState>,
  checklistCheckedByItemId: Record<string, boolean>,
): string {
  const sections: string[][] = [];
  const headerLines = [`BriefReady Draft Brief — ${result.project_type_detected}`];

  if (result.audit_status === "unavailable" || result.brief.audit_status === "unavailable") {
    headerLines.push(result.brief.banner ?? UNVERIFIED_BANNER_TEXT);
  }
  sections.push(headerLines);

  sections.push(
    formatBriefSection(
      "Confirmed Scope",
      result.brief.confirmed_entries,
      editsByItemId,
    ),
  );

  sections.push(
    formatBriefSection(
      "Unverified (pending semantic audit)",
      result.brief.unverified_entries,
      editsByItemId,
    ),
  );

  sections.push(
    formatBriefSection(
      "To Be Confirmed",
      result.brief.to_be_confirmed_entries,
      editsByItemId,
    ),
  );

  const checklistLines = ["Checklist"];
  if (result.brief.checklist.length === 0) {
    checklistLines.push("- None");
  } else {
    for (const entry of result.brief.checklist) {
      checklistLines.push(
        formatChecklistLine(entry, editsByItemId, checklistCheckedByItemId),
      );
    }
  }
  sections.push(checklistLines);

  const sortedQuestions = [...result.questions].sort(
    (a, b) => a.priority_rank - b.priority_rank,
  );
  const questionLines = ["Prioritized Questions"];
  if (sortedQuestions.length === 0) {
    questionLines.push("- None");
  } else {
    for (const question of sortedQuestions) {
      questionLines.push(formatQuestionLine(question));
    }
  }
  sections.push(questionLines);

  return sections.map((lines) => lines.join("\n")).join("\n\n");
}
