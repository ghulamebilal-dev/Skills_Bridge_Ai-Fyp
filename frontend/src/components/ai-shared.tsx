"use client";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BookOpen, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { modeLabel, statusTone, type AiStatus, type Citation } from "@/lib/ai";
import { Badge } from "@/components/ui";
import { CitationChip } from "@/components/blueprint";

export function AiStatusBadge({ label }: { label?: string | null }) {
  if (!label) return null;
  return <Badge tone={statusTone(label)}>{label}</Badge>;
}

export function ModeBadge({ mode }: { mode?: string | null }) {
  const isLlm = mode === "llm";
  return (
    <Badge tone={isLlm ? "mint" : "amber"}>
      {isLlm ? "LLM" : modeLabel(mode)}
    </Badge>
  );
}

export function useAiStatus() {
  return useQuery({
    queryKey: ["ai-status"],
    queryFn: () => api<AiStatus>("/ai/status"),
    retry: 1,
  });
}

/**
 * Honest provider banner. With no LLM credentials this reads
 * "AI Provider Not Configured" and explains the deterministic fallback —
 * fallback answers are never presented as LLM output.
 */
export function ProviderBanner() {
  const status = useAiStatus();
  if (status.isLoading) {
    return (
      <p className="rounded-xl border border-[#DCE8F7] bg-white p-3 text-sm text-[#5B7290]" role="status">
        Checking AI provider status…
      </p>
    );
  }
  if (status.isError || !status.data) {
    return (
      <p className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" role="alert">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        AI status could not be loaded. Answers may be unavailable or use the
        deterministic fallback.
      </p>
    );
  }
  const d = status.data;
  const providerLabel = d.provider?.status_label
    ?? (d.ai_configured || d.provider?.configured
      ? "AI Provider Configured" : "AI Provider Not Configured");
  const configured = Boolean(d.ai_configured || d.provider?.configured);
  return (
    <div className="rounded-xl border border-[#DCE8F7] bg-[#F5F9FF] p-3" role="status"
      aria-label="AI provider status">
      <p className="flex flex-wrap items-center gap-2 text-sm">
        <Sparkles className="h-4 w-4 text-[#0B5ED7]" aria-hidden />
        <AiStatusBadge label={providerLabel} />
        {d.embedding?.status_label && <AiStatusBadge label={d.embedding.status_label} />}
        {(d.models ?? []).map((m, i) => (
          <span key={`${m.name ?? m.task ?? i}`} className="flex items-center gap-1 text-xs text-[#5B7290]">
            {m.name ?? m.task}
            <AiStatusBadge label={m.status_label ?? m.status} />
          </span>
        ))}
      </p>
      <p className="mt-1.5 text-sm text-[#5B7290]">
        {configured
          ? <>Provider: {d.provider?.provider ?? "configured"}
              {d.provider?.model ? ` · ${d.provider.model}` : ""}. </> : null}
        {!configured &&
          "No LLM provider is configured, so answers come from a deterministic fallback based on your real SkillBridge data and uploaded documents — not from a language model. "}
        {d.detail ?? ""}
      </p>
    </div>
  );
}

export function CitationsList({ citations }: { citations?: Citation[] | null }) {
  if (!citations || citations.length === 0) return null;
  return (
    <div className="mt-3">
      <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[#0A2540]">
        <BookOpen className="h-3.5 w-3.5" aria-hidden /> Sources
      </p>
      <ul className="mt-1.5 space-y-2">
        {citations.map((c, i) => (
          <li key={c.chunk_id ?? `${c.document_id ?? "doc"}-${i}`}
            className="rounded-lg border border-[#DCE8F7] bg-[#F5F9FF] p-2.5 text-sm">
            <p className="flex flex-wrap items-center gap-2 font-semibold text-[#0F2A44]">
              <CitationChip citation={c} index={i} />
              {c.page != null && <span className="font-normal text-[#5B7290]"> · page {c.page}</span>}
              {c.score != null && (
                <span className="font-normal text-[#5B7290]"> · relevance {c.score.toFixed(2)}</span>)}
            </p>
            {c.snippet && <p className="mt-0.5 text-[#5B7290]" dir="auto">{c.snippet}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}
