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
const LONG_CONTEXT_THRESHOLD_CHARS = 220;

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
        className="flex items-start gap-2.5 rounded-[10px] border border-[#B7791F]/35 bg-[#FFFBEB] px-3 py-2.5 text-xs text-[#78350F]"
      >
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#B7791F]" aria-hidden="true" />
        <div className="min-w-0 space-y-0.5">
          <p className="font-semibold">Source match failed</p>
          <p className="leading-relaxed text-[#854D0E]">
            The candidate quote could not be verified verbatim in the client request. Human review
            is required.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2 rounded-[10px] border border-dashed border-[#E6E8EF] bg-[#F7F8FA] px-3 py-2.5 text-xs text-[#667085]">
      <FileQuestion className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        <span className="font-medium text-[#171923]">{evidenceLabel ?? "Not provided"}</span>
        <span className="ml-1.5">— No supporting client quote exists in the request.</span>
      </div>
    </div>
  );
}

/**
 * Renders verified or ambiguous source evidence quote cards cleanly separated from AI prose,
 * supporting mobile wrapping and expandable context details.
 */
export function QuoteCardList({ evidence, evidenceLabel, rawText }: QuoteCardListProps) {
  if (evidence === null) {
    return <MissingEvidenceCard evidenceLabel={evidenceLabel} />;
  }

  const { verbatim_phrase, surrounding_context, occurrence_count, matched_by_context } = evidence;
  const segments = segmentContextByPhrase(surrounding_context, verbatim_phrase);
  const isLongContext = surrounding_context.length > LONG_CONTEXT_THRESHOLD_CHARS;
  const rawOccurrences =
    !matched_by_context && rawText ? findRawOccurrences(rawText, verbatim_phrase) : [];

  return (
    <div
      className={`space-y-2.5 rounded-[10px] border border-[#E6E8EF] bg-[#F7F8FA] p-3 text-xs ${
        matched_by_context
          ? "border-l-[3px] border-l-[#16865B]"
          : "border-l-[3px] border-l-[#B7791F]"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-medium text-[#171923]">
          <Quote className="h-3.5 w-3.5 shrink-0 text-[#5955D9]" aria-hidden="true" />
          <span>Verified Source Evidence</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge className="border border-[#E6E8EF] bg-white font-medium text-[#667085] tabular-nums">
            {occurrence_count} {occurrence_count === 1 ? "occurrence" : "occurrences"}
          </Badge>
          {matched_by_context ? (
            <Badge className="border border-[#16865B]/30 bg-[#ECFDF5] font-medium text-[#0F5C3E]">
              Unique context match
            </Badge>
          ) : (
            <Badge className="border border-[#B7791F]/40 bg-[#FFFBEB] font-semibold text-[#78350F]">
              Ambiguous occurrence
            </Badge>
          )}
        </div>
      </div>

      {isLongContext ? (
        <details className="rounded-[8px] border border-[#E6E8EF] bg-white px-3 py-2">
          <summary className="cursor-pointer font-medium text-[#171923]">
            Expand surrounding source context ({surrounding_context.length} chars)
          </summary>
          <blockquote className="mt-2 break-words [overflow-wrap:anywhere] border-t border-[#E6E8EF] pt-2 font-sans leading-relaxed text-[#171923]">
            {segments.map((segment, index) =>
              segment.highlighted ? (
                <mark
                  key={index}
                  className="rounded-sm bg-amber-200/80 px-0.5 font-semibold text-[#171923] underline decoration-[#B7791F] decoration-2 underline-offset-2"
                >
                  {segment.text}
                </mark>
              ) : (
                <span key={index}>{segment.text}</span>
              ),
            )}
          </blockquote>
        </details>
      ) : (
        <blockquote className="break-words [overflow-wrap:anywhere] rounded-[8px] border border-[#E6E8EF] bg-white px-3 py-2 font-sans leading-relaxed text-[#171923]">
          {segments.map((segment, index) =>
            segment.highlighted ? (
              <mark
                key={index}
                className="rounded-sm bg-amber-200/80 px-0.5 font-semibold text-[#171923] underline decoration-[#B7791F] decoration-2 underline-offset-2"
              >
                {segment.text}
              </mark>
            ) : (
              <span key={index}>{segment.text}</span>
            ),
          )}
        </blockquote>
      )}

      <p className="break-words [overflow-wrap:anywhere] text-[11px] text-[#667085]">
        Verbatim phrase:{" "}
        <code className="break-words [overflow-wrap:anywhere] rounded bg-white px-1.5 py-0.5 font-mono text-[#171923] border border-[#E6E8EF]">
          {verbatim_phrase}
        </code>
      </p>

      {!matched_by_context && (
        <div
          role="note"
          className="space-y-2 rounded-[8px] border border-[#B7791F]/35 bg-[#FFFBEB] px-3 py-2 text-xs text-[#78350F]"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#B7791F]" aria-hidden="true" />
            <div className="min-w-0 space-y-0.5">
              <p className="font-semibold">
                Ambiguous repeated phrase — human review required
              </p>
              <p className="leading-relaxed text-[#854D0E]">
                This phrase appears {occurrence_count} times in the client request and could not be
                uniquely isolated by surrounding context. No single occurrence was assumed
                authoritative.
              </p>
            </div>
          </div>

          {rawOccurrences.length > 0 && (
            <details className="rounded-[8px] border border-[#B7791F]/30 bg-white px-2.5 py-1.5">
              <summary className="cursor-pointer font-medium text-[#78350F]">
                Inspect all {rawOccurrences.length} occurrences in source text
              </summary>
              <ul className="mt-2 space-y-1.5">
                {rawOccurrences.map((occ) => (
                  <li
                    key={`${occ.startUtf16}-${occ.endUtf16}`}
                    className="break-words [overflow-wrap:anywhere] rounded border border-[#E6E8EF] bg-[#F7F8FA] px-2 py-1 text-[11px] text-[#171923]"
                  >
                    <span className="mr-1.5 font-semibold text-[#667085] tabular-nums">
                      #{occ.index} [{occ.startUtf16}, {occ.endUtf16}):
                    </span>
                    <span>{occ.prefix}</span>
                    <mark className="rounded-sm bg-amber-200/80 px-0.5 font-semibold text-[#171923]">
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
