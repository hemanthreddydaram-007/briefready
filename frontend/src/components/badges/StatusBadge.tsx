import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { PrimaryStatus, RequirementFlag } from "@/types/api";

export type StatusBadgeKind =
  | PrimaryStatus
  | RequirementFlag
  | "Suggestion";

interface BadgeSpec {
  icon: string;
  label: string;
  cssClass: string;
  roleDescription: string;
}

const BADGE_SPEC_MAP: Record<StatusBadgeKind, BadgeSpec> = {
  Confirmed: {
    icon: "✓",
    label: "Confirmed",
    cssClass: "br-badge-confirmed",
    roleDescription: "Primary status: Confirmed",
  },
  Unclear: {
    icon: "?",
    label: "Unclear",
    cssClass: "br-badge-unclear",
    roleDescription: "Primary status: Unclear",
  },
  Missing: {
    icon: "∅",
    label: "Missing",
    cssClass: "br-badge-missing",
    roleDescription: "Primary status: Missing",
  },
  Conflict: {
    icon: "!",
    label: "Conflict",
    cssClass: "br-badge-conflict",
    roleDescription: "Flag: Conflict",
  },
  Vagueness: {
    icon: "~",
    label: "Vagueness",
    cssClass: "br-badge-vagueness",
    roleDescription: "Flag: Vagueness",
  },
  "Needs human review": {
    icon: "⚑",
    label: "Needs human review",
    cssClass: "br-badge-review",
    roleDescription: "Flag: Needs human review",
  },
  Suggestion: {
    icon: "+",
    label: "Suggestion \u2014 not client-confirmed",
    cssClass: "br-badge-suggestion",
    roleDescription: "Non-committal suggestion",
  },
};

export interface StatusBadgeProps {
  kind: StatusBadgeKind;
  className?: string;
}

/**
 * Renders a greyscale-legible BriefReady status, flag, or suggestion badge
 * with its canonical bracketed text icon and label.
 */
export function StatusBadge({ kind, className }: StatusBadgeProps) {
  const spec = BADGE_SPEC_MAP[kind];
  const displayText = `[${spec.icon}] ${spec.label}`;

  return (
    <Badge
      data-badge-kind={kind}
      title={spec.roleDescription}
      className={cn("br-badge", spec.cssClass, className)}
    >
      {displayText}
    </Badge>
  );
}
