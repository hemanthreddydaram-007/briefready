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
  { badgeClass: string; description: string }
> = {
  confirmed: {
    badgeClass: "br-badge-confirmed",
    description: "Verified Confirmed scope item",
  },
  unverified: {
    badgeClass: "br-badge-unclear",
    description: "Pending semantic audit",
  },
  to_be_confirmed: {
    badgeClass: "br-badge-missing",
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
 * Renders the 1-to-1 requirement checklist with interactive toggle checkboxes
 * and greyscale-legible checklist state badges (`confirmed`, `unverified`, `to_be_confirmed`).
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
      <CardHeader className="flex flex-row items-start justify-between gap-3 space-y-0">
        <div className="space-y-1">
          <CardTitle>Scope Checklist</CardTitle>
          <CardDescription>
            1-to-1 coverage across all extracted requirement items (advisory suggestions excluded).
          </CardDescription>
        </div>
        <Badge className="shrink-0 border border-border bg-muted font-medium tabular-nums text-foreground">
          {checkedCount} / {checklist.length} checked
        </Badge>
      </CardHeader>

      <CardContent>
        {checklist.length === 0 ? (
          <p className="rounded-md border border-dashed border-border px-3 py-2.5 text-xs text-muted-foreground">
            No checklist items available.
          </p>
        ) : (
          <ul className="space-y-2">
            {checklist.map((entry) => {
              const isChecked = Boolean(checkedByItemId[entry.item_id]);
              const stateStyle = CHECKLIST_STATE_STYLE_MAP[entry.state];
              const editState = editsByItemId?.[entry.item_id];
              const displayLabel = getEffectiveItemText(entry.label, editState);

              return (
                <li
                  key={entry.item_id}
                  data-checklist-item-id={entry.item_id}
                  className="rounded-md border border-border bg-background p-2.5"
                >
                  <label className="flex cursor-pointer items-start justify-between gap-3">
                    <span className="flex items-start gap-2.5">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => onToggleItem(entry.item_id)}
                        className="mt-0.5 h-4 w-4 rounded border-border accent-primary"
                      />
                      <span
                        className={cn(
                          "text-sm leading-snug",
                          isChecked ? "text-muted-foreground line-through" : "text-foreground",
                        )}
                      >
                        {displayLabel}
                      </span>
                    </span>

                    <span className="flex shrink-0 flex-wrap items-center justify-end gap-1.5">
                      {editState?.is_freelancer_edited && (
                        <Badge className="border border-amber-700/40 bg-amber-50 font-medium text-amber-950">
                          {editState.review_badge ?? FREELANCER_REVIEW_LABEL}
                        </Badge>
                      )}
                      <Badge
                        title={stateStyle.description}
                        data-checklist-state={entry.state}
                        className={cn("br-badge", stateStyle.badgeClass)}
                      >
                        {entry.state}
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
