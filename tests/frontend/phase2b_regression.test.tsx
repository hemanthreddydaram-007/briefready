import assert from "node:assert/strict";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { ChecklistPanel } from "@/components/brief/ChecklistPanel";
import { EditableBriefPanel } from "@/components/brief/EditableBriefPanel";
import { FindingsPanel } from "@/components/findings/FindingsPanel";
import {
  RequestInputPanel,
  SAMPLE_CLIENT_REQUEST,
  applySampleRequest,
} from "@/components/input/RequestInputPanel";
import { StatusBanners } from "@/components/states/StatusBanners";
import { ResultsWorkspace } from "@/components/workspace/ResultsWorkspace";
import { ApiClientError } from "@/lib/api/client";
import {
  FREELANCER_REVIEW_LABEL,
  formatBriefForClipboard,
  getEffectiveItemText,
} from "@/lib/copy/formatBriefForClipboard";
import { validateInputBounds } from "@/lib/validation/inputBounds";
import {
  mergeBriefEditsOnRetry,
  resolveRetryAuditError,
} from "@/state/useWorkspaceStore";
import type { AnalyzeResponse, ClientBriefEditState } from "@/types/api";

function makeSampleAnalyzeResponse(auditStatus: "verified" | "unavailable" = "verified"): AnalyzeResponse {
  const isVerified = auditStatus === "verified";
  return {
    request_id: "req_test_001",
    project_type_detected: "Business Website",
    audit_status: auditStatus,
    warning_banner: isVerified ? null : "UNVERIFIED DRAFT — semantic audit unavailable",
    retry_audit_available: !isVerified,
    retry_snapshot: isVerified
      ? null
      : {
          snapshot: {
            schema_version: 1,
            request_id: "req_test_001",
            issued_at: "2026-12-05T04:00:00Z",
            expires_at: "2026-12-05T04:15:00Z",
            raw_text_sha256: "a".repeat(64),
            project_type_detected: "Business Website",
            pre_audit_candidate_items: [],
            suggestions: [],
            questions: [],
            model_call1: "gemini-2.5-flash",
            call1_latency_ms: 10,
          },
          signature: "b".repeat(64),
        },
    items: [
      {
        id: "r1",
        category: "constraint",
        summary: "Original mobile-friendly layout requirement",
        status: isVerified ? "Confirmed" : "Unclear",
        flags: isVerified ? ["Vagueness"] : ["Vagueness", "Needs human review"],
        conflict_id: null,
        conflict_summary: null,
        unresolved_reason: isVerified ? null : "Pending semantic audit.",
        evidence: {
          verbatim_phrase: "Make it mobile-friendly",
          surrounding_context: "Make it mobile-friendly.",
          occurrence_count: 1,
          matched_by_context: true,
        },
        evidence_label: null,
        audit_disposition: isVerified ? "passed" : "unavailable",
        audit_note: isVerified ? "Verified." : null,
      },
    ],
    suggestions: [],
    questions: [
      {
        id: "q1",
        priority_rank: 1,
        question: "What launch date do you need?",
        impact_areas: ["schedule"],
        related_item_ids: ["r1"],
        is_conflict_question: false,
      },
    ],
    brief: {
      audit_status: auditStatus,
      banner: isVerified ? null : "UNVERIFIED DRAFT — semantic audit unavailable",
      confirmed_entries: isVerified
        ? [
            {
              item_id: "r1",
              text: "Original mobile-friendly layout requirement",
              source_phrase: "Make it mobile-friendly",
              marker: null,
            },
          ]
        : [],
      unverified_entries: isVerified
        ? []
        : [
            {
              item_id: "r1",
              text: "Original mobile-friendly layout requirement",
              source_phrase: "Make it mobile-friendly",
              marker: "Unverified — pending semantic audit",
            },
          ],
      to_be_confirmed_entries: [],
      checklist: [
        {
          item_id: "r1",
          label: "Original mobile-friendly layout requirement",
          state: isVerified ? "confirmed" : "unverified",
        },
      ],
    },
    meta: {
      model_call1: "gemini-2.5-flash",
      model_call2: "gemini-2.5-pro",
      latency_ms: 25,
      call1_latency_ms: 10,
      call2_latency_ms: isVerified ? 15 : null,
      audit_failure_code: isVerified ? null : "LLM_TIMEOUT",
      retry_after_seconds: null,
    },
  };
}

test("checklist sync: displays edited text, freelancer-review status, clipboard sync, and never mutates original analysis", () => {
  const result = makeSampleAnalyzeResponse("verified");
  const snapshotBefore = JSON.stringify(result);

  const editsByItemId: Record<string, ClientBriefEditState> = {
    r1: {
      item_id: "r1",
      original_status: "Confirmed",
      edited_text: "Edited responsive design on desktop and mobile",
      is_freelancer_edited: true,
      review_badge: FREELANCER_REVIEW_LABEL,
    },
  };
  const checkedByItemId: Record<string, boolean> = { r1: true };

  assert.equal(
    getEffectiveItemText("Original mobile-friendly layout requirement", editsByItemId.r1),
    "Edited responsive design on desktop and mobile",
  );

  const checklistHtml = renderToStaticMarkup(
    React.createElement(ChecklistPanel, {
      checklist: result.brief.checklist,
      checkedByItemId,
      onToggleItem: () => {},
      editsByItemId,
    }),
  );

  assert.match(checklistHtml, /Edited responsive design on desktop and mobile/);
  assert.doesNotMatch(checklistHtml, /Original mobile-friendly layout requirement/);
  assert.match(checklistHtml, /Freelancer-reviewed — client confirmation pending/);
  assert.match(checklistHtml, /checked/);

  const clipboardText = formatBriefForClipboard(result, editsByItemId, checkedByItemId);
  assert.match(clipboardText, /- Edited responsive design on desktop and mobile/);
  assert.match(
    clipboardText,
    /- \[x\] Edited responsive design on desktop and mobile \[confirmed\] \[Freelancer-reviewed — client confirmation pending\.\]/,
  );
  assert.doesNotMatch(clipboardText, /Original mobile-friendly layout requirement/);

  // Original analysis result must never be mutated
  assert.equal(JSON.stringify(result), snapshotBefore);
});

test("sample request: button renders prominently, populates text without auto-submitting, supports edits, and keeps empty validation intact", () => {
  assert.equal(
    SAMPLE_CLIENT_REQUEST,
    "Build a modern website for my business. It should have a homepage, products page, customer login, online payments and an admin panel. Make it mobile-friendly. I need everything completed as soon as possible.",
  );

  let rawTextState = "";
  let analyzeCalls = 0;
  const onChangeRawText = (next: string) => {
    rawTextState = next;
  };
  const onAnalyze = () => {
    analyzeCalls += 1;
  };

  const emptyHtml = renderToStaticMarkup(
    React.createElement(RequestInputPanel, {
      rawText: rawTextState,
      onChangeRawText,
      onAnalyze,
      analysisState: "idle",
    }),
  );
  assert.match(emptyHtml, /Try sample request/);
  const emptyAnalyzeBtn = emptyHtml.match(/<button[^>]*>Analyze Request<\/button>/);
  assert.ok(emptyAnalyzeBtn);
  assert.match(emptyAnalyzeBtn[0], /\sdisabled(?:=""|\s|>)/);

  // Busy state blocks sample loading
  assert.equal(applySampleRequest(true, onChangeRawText), false);
  assert.equal(rawTextState, "");

  // Clicking "Try sample request" populates textarea without triggering analysis
  assert.equal(applySampleRequest(false, onChangeRawText), true);
  assert.equal(rawTextState, SAMPLE_CLIENT_REQUEST);
  assert.equal(analyzeCalls, 0);

  const loadedHtml = renderToStaticMarkup(
    React.createElement(RequestInputPanel, {
      rawText: rawTextState,
      onChangeRawText,
      onAnalyze,
      analysisState: "idle",
    }),
  );
  assert.match(loadedHtml, /Build a modern website for my business\./);
  const loadedAnalyzeBtn = loadedHtml.match(/<button[^>]*>Analyze Request<\/button>/);
  assert.ok(loadedAnalyzeBtn);
  assert.doesNotMatch(loadedAnalyzeBtn[0], /\sdisabled(?:=""|\s|>)/);

  // User can edit the loaded sample request cleanly and empty validation still guards blank input
  const editedSample = `${rawTextState} Launch in January.`;
  assert.equal(validateInputBounds(editedSample).valid, true);
  assert.equal(validateInputBounds("").valid, false);
  assert.equal(validateInputBounds("   \n\t ").errorCode, "INPUT_EMPTY");
});

test("retry behaviour: 410 SNAPSHOT_EXPIRED and 400 INVALID_RETRY_SNAPSHOT disable retry button with fresh-analysis message", () => {
  const expiredErr = new ApiClientError("Expired", {
    status: 410,
    retryable: false,
    errorResponse: {
      request_id: "req_exp",
      error: {
        code: "SNAPSHOT_EXPIRED",
        message: "The retry snapshot has expired.",
        retryable: false,
        retry_after_seconds: null,
        details: {},
      },
    },
  });
  const invalidErr = new ApiClientError("Invalid HMAC", {
    status: 400,
    retryable: false,
    errorResponse: {
      request_id: "req_inv",
      error: {
        code: "INVALID_RETRY_SNAPSHOT",
        message: "Retry snapshot signature verification failed.",
        retryable: false,
        retry_after_seconds: null,
        details: {},
      },
    },
  });
  const transientErr = new ApiClientError("Service busy", {
    status: 503,
    retryable: true,
    errorResponse: {
      request_id: "req_503",
      error: {
        code: "LLM_UNAVAILABLE",
        message: "Temporarily unavailable.",
        retryable: true,
        retry_after_seconds: null,
        details: {},
      },
    },
  });

  const resolved410 = resolveRetryAuditError(expiredErr);
  assert.equal(resolved410.isTerminal, true);
  assert.equal(resolved410.retryable, false);
  assert.match(resolved410.message, /fresh analysis/i);

  const resolved400 = resolveRetryAuditError(invalidErr);
  assert.equal(resolved400.isTerminal, true);
  assert.equal(resolved400.retryable, false);
  assert.match(resolved400.message, /fresh analysis/i);

  const resolved503 = resolveRetryAuditError(transientErr);
  assert.equal(resolved503.isTerminal, false);
  assert.equal(resolved503.retryable, true);

  for (const terminal of [resolved410, resolved400]) {
    const bannerHtml = renderToStaticMarkup(
      React.createElement(StatusBanners, {
        healthState: "connected",
        healthError: null,
        lastCheckedAt: null,
        onRetryHealth: () => {},
        analysisState: "error",
        analysisError: terminal.message,
        analysisRetryable: terminal.retryable,
        retryTerminalError: terminal.message,
        auditStatus: "unavailable",
        warningBanner: "UNVERIFIED DRAFT — semantic audit unavailable",
        retryAuditAvailable: true,
        onRetryAnalysis: () => {},
        onRetryAudit: () => {},
      }),
    );

    assert.match(bannerHtml, /fresh analysis/i);
    const retryBtnMatch = bannerHtml.match(/<button[^>]*>[\s\S]*?Retry Semantic Audit<\/button>/);
    assert.ok(retryBtnMatch);
    assert.match(retryBtnMatch[0], /\sdisabled(?:=""|\s|>)/);
    assert.doesNotMatch(bannerHtml, /Retry Analysis/);
  }
});

test("successful retry preserves existing freelancer edits and review badge across verified recovery", () => {
  const existingEdits: Record<string, ClientBriefEditState> = {
    r1: {
      item_id: "r1",
      original_status: "Unclear",
      edited_text: "Mobile-friendly responsive web app (verified edit)",
      is_freelancer_edited: true,
      review_badge: FREELANCER_REVIEW_LABEL,
    },
  };
  const verifiedResult = makeSampleAnalyzeResponse("verified");
  const mergedEdits = mergeBriefEditsOnRetry(existingEdits, verifiedResult.items);

  assert.equal(mergedEdits.r1.edited_text, "Mobile-friendly responsive web app (verified edit)");
  assert.equal(mergedEdits.r1.original_status, "Confirmed");
  assert.equal(mergedEdits.r1.is_freelancer_edited, true);
  assert.equal(mergedEdits.r1.review_badge, FREELANCER_REVIEW_LABEL);

  const checklistHtml = renderToStaticMarkup(
    React.createElement(ChecklistPanel, {
      checklist: verifiedResult.brief.checklist,
      checkedByItemId: { r1: true },
      onToggleItem: () => {},
      editsByItemId: mergedEdits,
    }),
  );
  assert.match(checklistHtml, /Mobile-friendly responsive web app \(verified edit\)/);
  assert.match(checklistHtml, /Freelancer-reviewed — client confirmation pending/);
  assert.match(checklistHtml, /checked/);
});

test("findings panel: renders exact backend evidence fields when present and Source match failed without fabricating quotes when evidence is null", () => {
  const sampleItems = [
    {
      id: "r1",
      category: "deliverable" as const,
      summary: "Build a modern website for my business",
      status: "Unclear" as const,
      flags: ["Vagueness" as const, "Needs human review" as const],
      conflict_id: null,
      conflict_summary: null,
      unresolved_reason:
        "Source evidence could not be matched verbatim against the original input; human review is required.",
      evidence: null,
      evidence_label: "Source match failed" as const,
      audit_disposition: "not_applicable" as const,
      audit_note: null,
    },
    {
      id: "r2",
      category: "timeline" as const,
      summary: "Completed as soon as possible",
      status: "Confirmed" as const,
      flags: ["Vagueness" as const],
      conflict_id: null,
      conflict_summary: null,
      unresolved_reason: null,
      evidence: {
        verbatim_phrase: "everything completed as soon as possible",
        surrounding_context: "I need everything completed as soon as possible.",
        occurrence_count: 1,
        matched_by_context: true,
      },
      evidence_label: null,
      audit_disposition: "passed" as const,
      audit_note: "Explicit vague timeline.",
    },
  ];

  const html = renderToStaticMarkup(
    React.createElement(FindingsPanel, {
      items: sampleItems,
      projectTypeDetected: "Website",
      rawText: SAMPLE_CLIENT_REQUEST,
    }),
  );

  // Source match failed item shows summary and failure notice, without displaying rejected evidence fields.
  assert.match(html, /Build a modern website for my business/);
  assert.match(html, /Source match failed/);

  // Grounded item shows normalized summary AND exact backend verbatim_phrase/surrounding_context casing.
  assert.match(html, /Completed as soon as possible/);
  assert.match(html, /<span>I need <\/span><mark[^>]*>everything completed as soon as possible<\/mark><span>\.<\/span>/);
  assert.match(html, /<code[^>]*>everything completed as soon as possible<\/code>/);
});

test("mobile checklist layout: label wraps cleanly without shrink-0 badge overflow trap", () => {
  const result = makeSampleAnalyzeResponse("verified");
  const editsByItemId: Record<string, ClientBriefEditState> = {
    r1: {
      item_id: "r1",
      original_status: "Confirmed",
      edited_text: "Edited concise copy",
      is_freelancer_edited: true,
      review_badge: FREELANCER_REVIEW_LABEL,
    },
  };

  const checklistHtml = renderToStaticMarkup(
    React.createElement(ChecklistPanel, {
      checklist: result.brief.checklist,
      checkedByItemId: {},
      onToggleItem: () => {},
      editsByItemId,
    }),
  );

  assert.match(checklistHtml, /<label[^>]*class="[^"]*flex-wrap[^"]*"/);
  assert.match(checklistHtml, /type="checkbox"[^>]*class="[^"]*shrink-0[^"]*"/);
  assert.match(checklistHtml, /data-checklist-state="confirmed"/);
  assert.match(checklistHtml, /whitespace-normal/);
  assert.doesNotMatch(checklistHtml, /flex shrink-0 flex-wrap items-center/);
});

test("banners & input: Clear button renders cleanly and transient audit retry avoids duplicate Retry Semantic Audit buttons", () => {
  const inputEmptyHtml = renderToStaticMarkup(
    React.createElement(RequestInputPanel, {
      rawText: "",
      onChangeRawText: () => {},
      onAnalyze: () => {},
      analysisState: "idle",
    }),
  );
  const clearBtnEmpty = inputEmptyHtml.match(/<button[^>]*aria-label="Clear client request"[^>]*>/);
  assert.ok(clearBtnEmpty);
  assert.match(clearBtnEmpty[0], /\sdisabled(?:=""|\s|>)/);

  const bannerHtml = renderToStaticMarkup(
    React.createElement(StatusBanners, {
      healthState: "connected",
      healthError: null,
      lastCheckedAt: null,
      onRetryHealth: () => {},
      hideHealthyBanner: true,
      analysisState: "error",
      analysisError: "Temporary error.",
      analysisRetryable: true,
      retryTerminalError: null,
      auditStatus: "unavailable",
      warningBanner: "UNVERIFIED DRAFT — semantic audit unavailable",
      retryAuditAvailable: true,
      onRetryAnalysis: () => {},
      onRetryAudit: () => {},
    }),
  );

  const retryMatches = bannerHtml.match(/Retry Semantic Audit<\/button>/g) ?? [];
  assert.equal(retryMatches.length, 1);
});

test("results workspace & brief document: renders all 5 accessible tabs, overview sections, and isolated suggestions", () => {
  const verified = makeSampleAnalyzeResponse("verified");
  const workspaceHtml = renderToStaticMarkup(
    React.createElement(ResultsWorkspace, {
      result: verified,
      rawText: SAMPLE_CLIENT_REQUEST,
      onChangeRawText: () => {},
      onAnalyze: () => {},
      analysisState: "ready",
      editsByItemId: {},
      checklistCheckedByItemId: {},
      onUpdateEdit: () => {},
      onToggleChecklistItem: () => {},
    }),
  );

  assert.match(workspaceHtml, /role="tablist"/);
  for (const label of ["Overview", "Requirements", "Draft brief", "Questions", "Suggestions"]) {
    assert.match(workspaceHtml, new RegExp(`role="tab"[^>]*>[\\s\\S]*?${label}`));
  }
  assert.match(workspaceHtml, /Audit: Verified/);
  assert.match(workspaceHtml, /req_test_001/);
  assert.match(workspaceHtml, /Confirmed requirements/);
  assert.match(workspaceHtml, /To-be-confirmed requirements/);
  assert.match(workspaceHtml, /Missing decisions/);
  assert.match(workspaceHtml, /Checklist progress/);
  assert.match(workspaceHtml, /No omitted client details/);

  let resetItemId: string | null = null;
  const briefHtml = renderToStaticMarkup(
    React.createElement(EditableBriefPanel, {
      result: verified,
      editsByItemId: {
        r1: {
          item_id: "r1",
          original_status: "Confirmed",
          edited_text: "Edited document line",
          is_freelancer_edited: true,
          review_badge: FREELANCER_REVIEW_LABEL,
        },
      },
      checklistCheckedByItemId: {},
      onUpdateEdit: () => {},
      onResetEdit: (id) => {
        resetItemId = id;
      },
    }),
  );
  assert.match(briefHtml, /Project Overview/);
  assert.match(briefHtml, /Confirmed Scope/);
  assert.match(briefHtml, /Freelancer-Reviewed Edits/);
  assert.match(briefHtml, /Edited document line/);
  assert.match(briefHtml, /aria-label="Revert edit for r1"/);
  assert.equal(resetItemId, null);

  const findingsEditedHtml = renderToStaticMarkup(
    React.createElement(FindingsPanel, {
      items: verified.items,
      projectTypeDetected: verified.project_type_detected,
      rawText: SAMPLE_CLIENT_REQUEST,
      editsByItemId: {
        r1: {
          item_id: "r1",
          original_status: "Confirmed",
          edited_text: "Edited requirement line",
          is_freelancer_edited: true,
          review_badge: FREELANCER_REVIEW_LABEL,
        },
      },
      onUpdateEdit: () => {},
      onResetEdit: () => {},
    }),
  );
  assert.match(findingsEditedHtml, /Edited requirement line/);
  assert.match(findingsEditedHtml, /aria-label="Revert edit for r1"/);
});
