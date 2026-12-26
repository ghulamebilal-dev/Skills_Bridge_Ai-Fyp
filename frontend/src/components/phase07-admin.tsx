"use client";
/** Phase 07 admin AI console section: provider status (never any key),
 * generation config, feature toggles, usage aggregates, recent errors and
 * search-index health for the AI Teaching Assistant. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity, AlertTriangle, BarChart3, Bot, Database, Gauge, Settings2,
} from "lucide-react";
import { Badge, Button, Field, Input, Spinner } from "@/components/ui";
import { EmptyNote, SectionCard, StatCard } from "@/components/role-shell";
import {
  aggregatePairs, itemsOf, p7, p7ErrorMessage, p7put, prettyKey,
  providerBadge,
  type AiConfig, type Phase07Status, type ProviderInfo,
} from "@/lib/phase07";

/** Canonical backend feature keys (chat/study/practice/insights/
 * programming/assignment_guidance). */
const FEATURE_LABELS: Record<string, string> = {
  chat: "AI chat",
  study: "Study tools (notes & flashcards)",
  practice: "AI practice quizzes",
  insights: "Learning insights",
  programming: "Code help",
  assignment_guidance: "Assignment guidance",
};

function Notice({ msg, error }: { msg?: string | null; error?: unknown }) {
  if (error)
    return <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{p7ErrorMessage(error)}</p>;
  if (msg)
    return <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900" role="status">{msg}</p>;
  return null;
}

function ProviderCard({ title, info }: {
  title: string; info?: ProviderInfo | null;
}) {
  return (
    <div className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
      <p className="flex flex-wrap items-center gap-2">
        <Bot className="h-5 w-5 text-[#0077e6]" aria-hidden />
        <strong className="flex-1 text-[#0F2A44]">{title}</strong>
        <Badge tone={info?.configured ? "mint" : "amber"}>
          {info?.configured ? "Configured" : "Not configured"}
        </Badge>
      </p>
      <dl className="mt-3 space-y-1 text-sm text-[#47617f]">
        {info?.label && <div><dt className="inline font-semibold text-[#0F2A44]">Mode: </dt><dd className="inline">{info.label}</dd></div>}
        {info?.mode && !info.label && <div><dt className="inline font-semibold text-[#0F2A44]">Mode: </dt><dd className="inline">{prettyKey(info.mode)}</dd></div>}
        {info?.provider && <div><dt className="inline font-semibold text-[#0F2A44]">Provider: </dt><dd className="inline">{info.provider}</dd></div>}
        {info?.model && <div><dt className="inline font-semibold text-[#0F2A44]">Model: </dt><dd className="inline">{info.model}</dd></div>}
        {!info?.configured && (
          <p className="text-xs">
            No provider key is set on the server, so the assistant answers
            from indexed course material only and labels answers honestly.
            Keys are managed in server configuration and are never shown here.
          </p>)}
      </dl>
    </div>
  );
}

function AggregateTable({ data, empty }: { data: unknown; empty: string }) {
  const pairs = aggregatePairs(data).slice(0, 60);
  if (!pairs.length) return <EmptyNote>{empty}</EmptyNote>;
  return (
    <div className="overflow-x-auto rounded-2xl border border-[#DCE8F7]">
      <table className="w-full text-left text-sm">
        <tbody>
          {pairs.map(([k, v], i) => (
            <tr key={`${k}-${i}`} className={i ? "border-t border-[#EFF6FF]" : ""}>
              <th scope="row" className="px-4 py-2.5 font-medium text-[#47617f]">{k}</th>
              <td className="px-4 py-2.5 text-right font-bold text-[#0F2A44]">{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function AdminPhase07Ai() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  // Drafts stay null until edited; displayed values derive from the API.
  const [temperatureDraft, setTemperature] = useState<string | null>(null);
  const [maxTokensDraft, setMaxTokens] = useState<string | null>(null);
  const [dailyQuotaDraft, setDailyQuota] = useState<string | null>(null);
  const [featuresDraft, setFeatures] =
    useState<Record<string, boolean> | null>(null);

  const status = useQuery({
    queryKey: ["phase07-status"],
    queryFn: () => p7<Phase07Status>("/status"), retry: 1,
  });
  const config = useQuery({
    queryKey: ["phase07-admin-config"],
    queryFn: () => p7<AiConfig>("/admin/ai-config"), retry: 1,
  });
  const usage = useQuery({
    queryKey: ["phase07-admin-usage"],
    queryFn: () => p7<Record<string, unknown>>("/admin/usage"), retry: 1,
  });
  const errors = useQuery({
    queryKey: ["phase07-admin-errors"],
    queryFn: () => p7<{ items?: Record<string, unknown>[] }
      | Record<string, unknown>[]>("/admin/errors"), retry: 1,
  });
  const indexHealth = useQuery({
    queryKey: ["phase07-admin-index-health"],
    queryFn: () => p7<Record<string, unknown>>("/admin/index-health"),
    retry: 1,
  });

  const temperature = temperatureDraft
    ?? (config.data?.temperature != null ? String(config.data.temperature) : "");
  const maxTokens = maxTokensDraft
    ?? (config.data?.max_tokens != null ? String(config.data.max_tokens) : "");
  const configQuota = config.data?.daily_quota ?? config.data?.daily_limit;
  const dailyQuota = dailyQuotaDraft
    ?? (configQuota != null ? String(configQuota) : "");
  const features: Record<string, boolean> = featuresDraft ?? (() => {
    const fromConfig = config.data?.features ?? {};
    const fromStatus = status.data?.features;
    const base: Record<string, boolean> = {};
    for (const key of Object.keys(FEATURE_LABELS)) {
      base[key] = fromConfig[key]
        ?? (fromStatus && !Array.isArray(fromStatus)
          ? fromStatus[key] !== false
          : Array.isArray(fromStatus) ? fromStatus.includes(key) : true);
    }
    for (const key of Object.keys(FEATURE_LABELS))
      if (key in fromConfig) base[key] = fromConfig[key];
    return base;
  })();

  const save = useMutation({
    mutationFn: () => p7put<AiConfig>("/admin/ai-config", {
      ...(temperature !== "" ? { temperature: Number(temperature) } : {}),
      ...(maxTokens !== "" ? { max_tokens: Number(maxTokens) } : {}),
      ...(dailyQuota !== "" ? { daily_quota: Number(dailyQuota) } : {}),
      features,
    }),
    onSuccess: () => {
      setMsg("AI configuration saved. It applies to new assistant requests.");
      setErr(null);
      void qc.invalidateQueries({ queryKey: ["phase07-admin-config"] });
      void qc.invalidateQueries({ queryKey: ["phase07-status"] });
    },
    onError: (e) => { setErr(e); setMsg(null); },
  });

  const errorItems = itemsOf(errors.data);
  const usageData = usage.data ?? {};
  const totals = (usageData.totals ?? {}) as Record<string, number>;
  const llm = config.data?.llm ?? status.data?.llm;
  const embedding = config.data?.embedding ?? status.data?.embedding;

  return (
    <div className="min-w-0 space-y-6">
      <Notice msg={msg} error={err} />

      <SectionCard title="AI Teaching Assistant — Provider Status"
        subtitle={providerBadge(status.data)}>
        {(status.isLoading || config.isLoading)
          && <Spinner label="Loading provider status…" />}
        {status.isError && <Notice error={status.error} />}
        <div className="grid gap-4 md:grid-cols-2">
          <ProviderCard title="Language model" info={llm} />
          <ProviderCard title="Embeddings / search index" info={embedding} />
        </div>
        {status.data?.quota && (
          <p className="mt-3 text-sm text-[#47617f]">
            Default daily quota per student:{" "}
            <strong className="text-[#0F2A44]">
              {status.data.quota.daily_limit ?? "—"} AI messages
            </strong>
          </p>)}
      </SectionCard>

      <SectionCard title="Assistant Configuration"
        subtitle="Generation settings, daily quota and feature switches. Provider keys stay in server configuration.">
        {config.isLoading && <Spinner label="Loading configuration…" />}
        {config.isError && <Notice error={config.error} />}
        <form className="grid gap-4 sm:grid-cols-3"
          onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <Field label="Temperature (0–2)">
            <Input type="number" step="0.1" min={0} max={2}
              value={temperature} aria-label="Temperature"
              onChange={(e) => setTemperature(e.target.value)}
              placeholder="e.g. 0.4" />
          </Field>
          <Field label="Max tokens per answer">
            <Input type="number" min={1} value={maxTokens}
              aria-label="Max tokens per answer"
              onChange={(e) => setMaxTokens(e.target.value)}
              placeholder="e.g. 1200" />
          </Field>
          <Field label="Daily quota per student">
            <Input type="number" min={0} value={dailyQuota}
              aria-label="Daily quota per student"
              onChange={(e) => setDailyQuota(e.target.value)}
              placeholder="e.g. 50" />
          </Field>
          <fieldset className="sm:col-span-3">
            <legend className="mb-2 flex items-center gap-2 text-sm font-bold text-[#0F2A44]">
              <Settings2 className="h-4 w-4 text-[#0077e6]" aria-hidden />
              Features
            </legend>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(features).map(([key, on]) => (
                <label key={key}
                  className={`flex cursor-pointer items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-sm font-medium transition motion-reduce:transition-none ${
                    on ? "border-[#00c2ff]/60 bg-[#EFF6FF] text-[#0F2A44]"
                      : "border-[#DCE8F7] bg-[#F5F9FF] text-[#47617f]"}`}>
                  <span>{FEATURE_LABELS[key] ?? prettyKey(key)}</span>
                  <input type="checkbox" checked={on}
                    aria-label={FEATURE_LABELS[key] ?? prettyKey(key)}
                    onChange={(e) => setFeatures(
                      { ...features, [key]: e.target.checked })}
                    className="h-4.5 w-4.5 accent-[#0077e6]" />
                </label>
              ))}
            </div>
            {Object.keys(features).length === 0 && !config.isLoading && (
              <EmptyNote>
                No feature switches were returned by the server yet.
              </EmptyNote>)}
          </fieldset>
          <div className="sm:col-span-3">
            <Button type="submit" disabled={save.isPending}>
              <Gauge className="h-4 w-4" aria-hidden />
              {save.isPending ? "Saving…" : "Save configuration"}
            </Button>
          </div>
        </form>
      </SectionCard>

      <SectionCard title="Usage"
        subtitle="Totals, usage by agent and by day across all students.">
        {usage.isLoading && <Spinner label="Loading usage…" />}
        {usage.isError && <Notice error={usage.error} />}
        {usage.data && (
          <>
            <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard label="Total AI requests" icon={Activity}
                value={String(totals.requests ?? "—")} />
              <StatCard label="Total tokens" icon={BarChart3}
                value={String(totals.tokens ?? "—")} />
              <StatCard label="Errors" icon={Bot}
                value={String(totals.errors ?? "—")} />
              <StatCard label="Avg latency (ms)" icon={Database}
                value={String(totals.avg_latency_ms ?? "—")} />
            </div>
            <div className="grid items-start gap-5 xl:grid-cols-2">
              <div>
                <h3 className="mb-2 text-sm font-bold text-[#0F2A44]">By agent</h3>
                <AggregateTable
                  data={usageData.by_agent ?? usageData.agents}
                  empty="No per-agent usage recorded yet." />
              </div>
              <div>
                <h3 className="mb-2 text-sm font-bold text-[#0F2A44]">By day</h3>
                <AggregateTable
                  data={usageData.by_day ?? usageData.daily}
                  empty="No daily usage recorded yet." />
              </div>
            </div>
          </>)}
      </SectionCard>

      <div className="grid items-start gap-6 xl:grid-cols-2">
        <SectionCard title="Recent Errors"
          subtitle="Latest assistant failures reported by the server.">
          {errors.isLoading && <Spinner label="Loading errors…" />}
          {errors.isError && <Notice error={errors.error} />}
          {errors.data && errorItems.length === 0 && (
            <EmptyNote>No recent AI errors. The assistant is healthy.</EmptyNote>)}
          <ul className="space-y-2">
            {errorItems.slice(0, 20).map((row, i) => (
              <li key={String(row.id ?? i)}
                className="rounded-xl border border-red-100 bg-red-50 px-3.5 py-2.5 text-sm text-red-900">
                <p className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                  <span className="min-w-0">
                    {String(row.message ?? row.error ?? row.detail
                      ?? "Unknown error")}
                    <span className="block text-xs text-red-700">
                      {[row.agent, row.provider_mode, row.created_at
                        ? new Date(String(row.created_at)).toLocaleString()
                        : null].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                </p>
              </li>
            ))}
          </ul>
        </SectionCard>

        <SectionCard title="Search Index Health"
          subtitle="Indexed course material powering grounded answers and citations.">
          {indexHealth.isLoading && <Spinner label="Loading index health…" />}
          {indexHealth.isError && <Notice error={indexHealth.error} />}
          {indexHealth.data && (
            <AggregateTable data={indexHealth.data}
              empty="No index health information returned yet." />)}
        </SectionCard>
      </div>
    </div>
  );
}
