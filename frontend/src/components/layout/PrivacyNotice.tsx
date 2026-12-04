import * as React from "react";
import { ShieldAlert } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { cn } from "@/lib/utils";

export interface PrivacyNoticeProps {
  className?: string;
}

/**
 * Displays the required Gemini API transmission disclosure and sensitive-data
 * warning before users paste client messages.
 */
export function PrivacyNotice({ className }: PrivacyNoticeProps = {}) {
  return (
    <Alert
      variant="default"
      aria-label="Privacy and data handling notice"
      className={cn(
        "border-slate-300 bg-slate-50 text-slate-900",
        className
      )}
    >
      <div className="flex items-start gap-3">
        <ShieldAlert
          className="mt-0.5 h-4 w-4 shrink-0 text-slate-700"
          aria-hidden="true"
        />
        <div className="space-y-1 text-xs leading-relaxed sm:text-sm">
          <p className="font-semibold text-slate-950">
            Privacy &amp; Data Handling Notice
          </p>
          <p className="text-slate-700">
            In analysis milestones, pasted client requests are transmitted to
            the Gemini API; BriefReady does not claim zero provider retention or
            formal security certification unless verified from provider terms.
          </p>
          <p className="font-medium text-slate-900">
            Never paste passwords, payment credentials, API keys, or unnecessary
            personal data.
          </p>
        </div>
      </div>
    </Alert>
  );
}
