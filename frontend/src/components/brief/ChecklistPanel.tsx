"use client";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  FREELANCER_REVIEW_LABEL,
  getEffectiveItemText,
} from "@/lib/copy/formatBriefForClipboard";
import { cn } from "@/lib/utils";
import type {
  ChecklistEntry,
  ChecklistState,
  ClientBriefEditState,
} from "@/types/api";

const CHECKLIST_STATE_STYLE_MAP: Record<
  ChecklistState,
  { badgeClass: string; label: string; description: string }
> = {
  confirmed: {
    badgeClass: "br-badge-confirmed",
    label: "Confirmed",
    description: "Verified Confirmed scope item",
  },
  unverified: {
    badgeClass: "br-badge-unclear",
    label: "Unverified",
    description: "Pending semantic audit",
  },
  to_be_confirmed: {
    badgeClass: "br-badge-missing",
    label: "To be confirmed",
    description: "Requires client confirmation",
  },
};

export interface ChecklistPanelProps {
  checklist: ChecklistEntry[];
  checkedByItemId: Record<string, boolean>;
  onToggleItem: (itemId: string) => void;
  editsByItemId?: Record<string, ClientBriefEditState>;
}

/**
 * Renders the 1-to-1 internal tracking checklist with wrap-safe mobile badges,
 * requirement ID linkage, and clear non-approval disclaimer.
 */
export function ChecklistPanel({
  checklist,
  checkedByItemId,
  onToggleItem,
  editsByItemId,
}: ChecklistPanelProps) {
  const checkedCount = checklist.reduce(
    (count, entry) => (checkedByItemId[entry.item_id] ? count + 1 : count),
    0,
  );

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-start justify-between gap-3 space-y-0 border-b border-[#E6E8EF]/70 pb-4">
        <div className="min-w-0 flex-1 space-y-1">
          <CardTitle className="text-base font-semibold text-[#171923]">Scope Checklist</CardTitle>
          <CardDescription className="text-xs text-[#667085] sm:text-sm">
            1-to-1 internal review checklist (advisory suggestions excluded; checking items never
            implies client sign-off).
          </CardDescription>
        </div>
        <Badge className="shrink-0 border border-[#E6E8EF] bg-[#F7F8FA] font-medium tabular-nums text-[#171923]">
          {checkedCount} / {checklist.length} checked
        </Badge>
      </CardHeader>

      <CardContent className="pt-4">
        {checklist.length === 0 ? (
          <p className="rounded-[10px] border border-dashed border-[#E6E8EF] bg-[#F7F8FA] px-3 py-2.5 text-xs text-[#667085]">
            No checklist items available.
          </p>
        ) : (
          <ul className="space-y-2.5">
            {checklist.map((entry) => {
              const isChecked = Boolean(checkedByItemId[entry.item_id]);
              const stateStyle = CHECKLIST_STATE_STYLE_MAP[entry.state];
              const editState = editsByItemId?.[entry.item_id];
              const displayLabel = getEffectiveItemText(entry.label, editState);

              return (
                <li
                  key={entry.item_id}
                  data-checklist-item-id={entry.item_id}
                  className="rounded-[10px] border border-[#E6E8EF] bg-white p-3 transition-colors hover:border-[#D0D5DD]"
                >
                  <label className="flex min-w-0 cursor-pointer flex-wrap items-start justify-between gap-2.5">
                    <span className="flex min-w-0 max-w-full flex-1 basis-[220px] items-start gap-2.5">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => onToggleItem(entry.item_id)}
                        className="mt-0.5 h-4 w-4 shrink-0 rounded border-[#D0D5DD] accent-[#5955D9]"
                      />
                      <span
                        className={cn(
                          "min-w-0 break-words [overflow-wrap:anywhere] text-sm leading-snug",
                          isChecked ? "text-[#667085] line-through" : "text-[#171923]",
                        )}
                      >
                        {displayLabel}
                      </span>
                    </span>

                    <span className="flex min-w-0 max-w-full flex-wrap items-center justify-start gap-1.5 sm:justify-end">
                      <Badge className="border border-[#E6E8EF] bg-[#F7F8FA] font-mono text-[11px] text-[#667085]">
                        {entry.item_id}
                      </Badge>
                      {editState?.is_freelancer_edited && (
                        <Badge className="max-w-full whitespace-normal border border-[#B7791F]/40 bg-[#FFFBEB] text-left font-medium leading-snug text-[#854D0E]">
                          {editState.review_badge ?? FREELANCER_REVIEW_LABEL}
                        </Badge>
                      )}
                      <Badge
                        title={stateStyle.description}
                        data-checklist-state={entry.state}
                        className={cn("br-badge", stateStyle.badgeClass)}
                      >
                        {stateStyle.label}
                      </Badge>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
