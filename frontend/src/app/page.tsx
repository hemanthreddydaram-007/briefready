"use client";

import { StatusBadge, type StatusBadgeKind } from "@/components/badges/StatusBadge";
import { RequestInputPanel } from "@/components/input/RequestInputPanel";
import { PrivacyNotice } from "@/components/layout/PrivacyNotice";
import { StatusBanners } from "@/components/states/StatusBanners";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useWorkspaceStore } from "@/state/useWorkspaceStore";

const PREVIEW_BADGE_KINDS: readonly StatusBadgeKind[] = [
  "Confirmed",
  "Unclear",
  "Missing",
  "Conflict",
  "Vagueness",
  "Needs human review",
  "Suggestion",
];

interface PlaceholderSection {
  title: string;
  description: string;
}

const OUTPUT_PLACEHOLDER_SECTIONS: readonly PlaceholderSection[] = [
  {
    title: "Draft Brief",
    description:
      "Confirmed, Unverified, and To-be-confirmed scope entries plus 1-to-1 checklist will render here in Milestone 2/3.",
  },
  {
    title: "Prioritized Questions",
    description:
      "Ranked client clarification questions (conflict questions prioritized first) will appear here after analysis.",
  },
  {
    title: "Suggestions",
    description:
      "Advisory items labelled \"Suggestion — not client-confirmed\" remain strictly isolated from confirmed scope.",
  },
];

/**
 * BriefReady M1 workspace shell integrating privacy disclosure, health banners,
 * raw client input bounds validation, and the M1 output preview card.
 */
export default function WorkspacePage() {
  const {
    rawText,
    setRawText,
    healthState,
    healthError,
    lastCheckedAt,
    checkBackendHealth,
  } = useWorkspaceStore();

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-5 px-4 py-6 sm:px-6 lg:px-8">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">BriefReady</h1>
            <Badge className="border border-border bg-muted font-medium text-foreground">
              M1 Project Foundation
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Turn informal client requests into evidence-backed briefs, open questions, and clear
            scope boundaries.
          </p>
        </div>
      </header>

      <PrivacyNotice />

      <StatusBanners
        healthState={healthState}
        healthError={healthError}
        lastCheckedAt={lastCheckedAt}
        onRetryHealth={checkBackendHealth}
      />

      <section
        aria-label="BriefReady Workspace"
        className="grid grid-cols-1 gap-6 lg:grid-cols-2"
      >
        <RequestInputPanel rawText={rawText} onChangeRawText={setRawText} />

        <Card className="flex h-full flex-col">
          <CardHeader>
            <CardTitle>M1 Foundation Output Preview</CardTitle>
            <CardDescription>
              Greyscale-legible requirement status and flag tokens defined by the frozen M0
              contract, alongside upcoming M2/M3 output sections.
            </CardDescription>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col gap-5">
            <div className="space-y-2 rounded-md border border-border bg-muted/30 p-3.5">
              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Contract Status &amp; Flag Taxonomy
              </p>
              <div className="flex flex-wrap gap-2">
                {PREVIEW_BADGE_KINDS.map((kind) => (
                  <StatusBadge key={kind} kind={kind} />
                ))}
              </div>
            </div>

            <div className="flex flex-1 flex-col gap-3">
              {OUTPUT_PLACEHOLDER_SECTIONS.map((section) => (
                <div
                  key={section.title}
                  className="rounded-md border border-dashed border-border bg-background p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold">{section.title}</h2>
                    <span className="text-xs text-muted-foreground">M2 Placeholder</span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                    {section.description}
                  </p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </section>
    </main>
  );
}
