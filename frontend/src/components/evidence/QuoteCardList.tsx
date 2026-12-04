"use client";

import { AlertTriangle, FileQuestion, Quote } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { EvidenceLabel, EvidenceRef } from "@/types/api";

export interface QuoteCardListProps {
  evidence: EvidenceRef | null;
  evidenceLabel: EvidenceLabel | null;
  rawText?: string;
}

interface TextSegment {
  text: string;
  highlighted: boolean;
}

interface RawOccurrenceSnippet {
  index: number;
  startUtf16: number;
  endUtf16: number;
  prefix: string;
  match: string;
  suffix: string;
}

const SNIPPET_RADIUS_CHARS = 36;

/**
 * Splits `context` into plain and highlighted segments using native UTF-16 `indexOf`.
 * Never invents character offsets or silently picks one occurrence when multiple match.
 */
function segmentContextByPhrase(context: string, phrase: string): TextSegment[] {
  if (!phrase || !context) {
    return [{ text: context, highlighted: false }];
  }

  const segments: TextSegment[] = [];
  let cursor = 0;

  while (cursor < context.length) {
    const matchIndex = context.indexOf(phrase, cursor);
    if (matchIndex === -1) {
      segments.push({ text: context.slice(cursor), highlighted: false });
      break;
    }

    if (matchIndex > cursor) {
      segments.push({ text: context.slice(cursor, matchIndex), highlighted: false });
    }

    const matchEnd = matchIndex + phrase.length;
    segments.push({ text: context.slice(matchIndex, matchEnd), highlighted: true });
    cursor = matchEnd;
  }

  return segments;
}

/**
 * Finds all UTF-16 occurrences of `phrase` in `rawText` with surrounding snippets
 * so ambiguous repeated phrases can be inspected without silently choosing one.
 */
function findRawOccurrences(rawText: string, phrase: string): RawOccurrenceSnippet[] {
  if (!rawText || !phrase) {
    return [];
  }

  const occurrences: RawOccurrenceSnippet[] = [];
  let searchFrom = 0;

  while (searchFrom <= rawText.length - phrase.length) {
    const start = rawText.indexOf(phrase, searchFrom);
    if (start === -1) {
      break;
    }

    const end = start + phrase.length;
    const snippetStart = Math.max(0, start - SNIPPET_RADIUS_CHARS);
    const snippetEnd = Math.min(rawText.length, end + SNIPPET_RADIUS_CHARS);

    occurrences.push({
      index: occurrences.length + 1,
      startUtf16: start,
      endUtf16: end,
      prefix: `${snippetStart > 0 ? "..." : ""}${rawText.slice(snippetStart, start)}`,
      match: rawText.slice(start, end),
      suffix: `${rawText.slice(end, snippetEnd)}${snippetEnd < rawText.length ? "..." : ""}`,
    });

    searchFrom = start + 1;
  }

  return occurrences;
}

/**
 * Renders the empty-evidence state (`Not provided` vs `Source match failed`).
 */
function MissingEvidenceCard({ evidenceLabel }: { evidenceLabel: EvidenceLabel | null }) {
  if (evidenceLabel === "Source match failed") {
    return (
      <div
        role="note"
        className="flex items-start gap-2.5 rounded-md border border-amber-700/50 bg-amber-50 px-3 py-2.5 text-xs text-amber-950"
      >
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-800" aria-hidden="true" />
        <div className="space-y-0.5">
          <p className="font-semibold">Source match failed</p>
          <p className="text-amber-900/90">
            The candidate quote could not be verified verbatim in the client request. Human review
            is required.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2 rounded-md border border-dashed border-border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
      <FileQuestion className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <div>
        <span className="font-medium text-foreground">{evidenceLabel ?? "Not provided"}</span>
        <span className="ml-1.5">— No supporting client quote exists in the request.</span>
      </div>
    </div>
  );
}

/**
 * Renders verified or ambiguous source evidence quote cards for a requirement item.
 */
export function QuoteCardList({ evidence, evidenceLabel, rawText }: QuoteCardListProps) {
  if (evidence === null) {
    return <MissingEvidenceCard evidenceLabel={evidenceLabel} />;
  }

  const { verbatim_phrase, surrounding_context, occurrence_count, matched_by_context } = evidence;
  const segments = segmentContextByPhrase(surrounding_context, verbatim_phrase);
  const rawOccurrences =
    !matched_by_context && rawText ? findRawOccurrences(rawText, verbatim_phrase) : [];

  return (
    <div className="space-y-2 rounded-md border border-border bg-muted/20 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-medium text-muted-foreground">
          <Quote className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Source Evidence</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge className="border border-border bg-background font-medium text-foreground tabular-nums">
            {occurrence_count} {occurrence_count === 1 ? "occurrence" : "occurrences"}
          </Badge>
          {matched_by_context ? (
            <Badge className="border border-emerald-700/30 bg-emerald-50 font-medium text-emerald-900">
              Unique context match
            </Badge>
          ) : (
            <Badge className="border border-amber-700/50 bg-amber-50 font-semibold text-amber-950">
              Ambiguous occurrence
            </Badge>
          )}
        </div>
      </div>

      <blockquote className="rounded border border-border/80 bg-background px-3 py-2 font-sans leading-relaxed text-foreground">
        {segments.map((segment, index) =>
          segment.highlighted ? (
            <mark
              key={index}
              className="rounded-sm bg-amber-200/80 px-0.5 font-semibold text-foreground underline decoration-amber-700 decoration-2 underline-offset-2"
            >
              {segment.text}
            </mark>
          ) : (
            <span key={index}>{segment.text}</span>
          )
        )}
      </blockquote>

      <p className="text-[11px] text-muted-foreground">
        Verbatim phrase: <code className="rounded bg-muted px-1 py-0.5">{verbatim_phrase}</code>
      </p>

      {!matched_by_context && (
        <div
          role="note"
          className="space-y-2 rounded-md border border-amber-700/50 bg-amber-50 px-3 py-2 text-xs text-amber-950"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-800" aria-hidden="true" />
            <div className="space-y-0.5">
              <p className="font-semibold">
                Ambiguous repeated phrase — human review required
              </p>
              <p className="text-amber-900/90">
                This phrase appears {occurrence_count} times in the client request and could not be
                uniquely isolated to one occurrence by surrounding context. No single occurrence was
                assumed authoritative.
              </p>
            </div>
          </div>

          {rawOccurrences.length > 0 && (
            <details className="rounded border border-amber-700/30 bg-white/80 px-2.5 py-1.5">
              <summary className="cursor-pointer font-medium text-amber-950">
                Inspect all {rawOccurrences.length} occurrences in source text
              </summary>
              <ul className="mt-2 space-y-1.5">
                {rawOccurrences.map((occ) => (
                  <li
                    key={`${occ.startUtf16}-${occ.endUtf16}`}
                    className="rounded border border-border/60 bg-background px-2 py-1 text-[11px] text-foreground"
                  >
                    <span className="mr-1.5 font-semibold text-muted-foreground tabular-nums">
                      #{occ.index} [{occ.startUtf16}, {occ.endUtf16}):
                    </span>
                    <span>{occ.prefix}</span>
                    <mark className="rounded-sm bg-amber-200/80 px-0.5 font-semibold text-foreground">
                      {occ.match}
                    </mark>
                    <span>{occ.suffix}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </div>
  );
}
