"use client";

import * as React from "react";
import { ChevronDown, ShieldCheck } from "lucide-react";
import { cn } from "@/lib/utils";

export interface PrivacyNoticeProps {
  className?: string;
}

/**
 * Displays the Gemini API transmission disclosure and sensitive-data boundary
 * notice in a calm, scannable layout with optional retention details.
 */
export function PrivacyNotice({ className }: PrivacyNoticeProps = {}) {
  const [expanded, setExpanded] = React.useState(false);

  return (
    <section
      aria-label="Privacy and data handling notice"
      className={cn(
        "rounded-[12px] border border-[#E6E8EF] bg-white px-4 py-3 text-xs text-[#171923] shadow-[0_1px_2px_rgba(23,25,35,0.03)]",
        className,
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2.5">
        <div className="flex min-w-0 flex-1 items-start gap-2.5">
          <ShieldCheck
            className="mt-0.5 h-4 w-4 shrink-0 text-[#5955D9]"
            aria-hidden="true"
          />
          <div className="min-w-0 space-y-1">
            <p className="font-medium text-[#171923]">
              Privacy &amp; Data Handling:{" "}
              <span className="font-normal text-[#667085]">
                Pasted client requests are sent to the Google Gemini API only for analysis.
              </span>
            </p>
            <p className="font-medium text-[#171923]">
              Never paste passwords, payment credentials, API keys, or unnecessary personal data.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          aria-expanded={expanded}
          aria-controls="privacy-retention-details"
          className="inline-flex min-h-[32px] shrink-0 items-center gap-1 rounded-[8px] px-2.5 py-1 text-xs font-medium text-[#667085] transition-colors hover:bg-[#F7F8FA] hover:text-[#171923] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9] focus-visible:ring-offset-1"
        >
          <span>{expanded ? "Hide details" : "Provider terms"}</span>
          <ChevronDown
            className={cn(
              "h-3.5 w-3.5 transition-transform duration-150",
              expanded && "rotate-180",
            )}
            aria-hidden="true"
          />
        </button>
      </div>

      {expanded && (
        <div
          id="privacy-retention-details"
          className="mt-2.5 border-t border-[#E6E8EF] pt-2.5 leading-relaxed text-[#667085]"
        >
          BriefReady does not persist client requests or briefs on its own servers, and does not
          claim zero provider retention or formal security certification beyond your active Gemini
          API provider terms. Local edits stay strictly in your current browser session.
        </div>
      )}
    </section>
  );
}
