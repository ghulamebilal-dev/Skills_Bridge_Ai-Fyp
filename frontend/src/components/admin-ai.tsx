"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bot } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/phase2";
import {
  breakdownPairs, fmtScalar,
  type AdminList, type AdminRow,
} from "@/lib/ai";
import { AiStatusBadge, ProviderBanner, useAiStatus } from "@/components/ai-shared";
import {
  Badge, Button, EmptyState, ErrorState, Field, Input, Select, Spinner, Textarea,
} from "@/components/ui";

function cell(row: AdminRow, keys: string[]): string {
  for (const key of keys) {
    const value = fmtScalar(row[key]);
    if (value) return value;
  }
  return "—";
}

function metricsText(row: AdminRow): string {
  const pairs = breakdownPairs(row.metrics ?? row.evaluation ?? row.results);
  return pairs.length > 0 ? pairs.map(([k, v]) => `${k}: ${v}`).join(" · ") : "—";
}

function DataTable({ headers, rows, emptyTitle, emptyBody }: {
  headers: string[]; rows: React.ReactNode[][]; emptyTitle: string; emptyBody: string;
}) {
  if (rows.length === 0) return <EmptyState title={emptyTitle} body={emptyBody} />;
  return (
    <div className="overflow-x-auto rounded-2xl border border-[#DCE8F7] bg-white">
      <table className="w-full text-left text-sm">
        <thead className="bg-[#F5F9FF]"><tr>
          {headers.map((h) => <th key={h} className="p-3">{h}</th>)}
        </tr></thead>
        <tbody>
          {rows.map((cells, i) => (
            <tr key={i} className="border-t border-[#DCE8F7]">
              {cells.map((c, j) => <td key={j} className="p-3 align-top">{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SectionQuery({ query, children }: {
  query: { isLoading: boolean; isError: boolean; error: unknown; refetch: () => unknown };
  children: React.ReactNode;
}) {
  if (query.isLoading) return <Spinner />;
  if (query.isError) {
    return <ErrorState message={(query.error as Error).message}
      onRetry={() => void query.refetch()} />;
  }
  return <>{children}</>;
}

export function AdminAI() {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [modelForm, setModelForm] = useState({ name: "", task: "", description: "" });
  const [datasetForm, setDatasetForm] = useState(
    { name: "", task: "", source_type: "REAL" });
  const [trainForm, setTrainForm] = useState(
    { dataset_id: "", algorithm: "ridge" });
  const [trainResult, setTrainResult] = useState<AdminRow | null>(null);

  const status = useAiStatus();
  const overview = useQuery({
    queryKey: ["ai-admin-overview"],
    queryFn: () => api<AdminRow>("/ai/admin/overview"), retry: 1,
  });
  const models = useQuery({
    queryKey: ["ai-admin-models"],
    queryFn: () => api<AdminList>("/ai/admin/models"), retry: 1,
  });
  const datasets = useQuery({
    queryKey: ["ai-admin-datasets"],
    queryFn: () => api<AdminList>("/ai/admin/datasets"), retry: 1,
  });
  const executions = useQuery({
    queryKey: ["ai-admin-executions"],
    queryFn: () => api<AdminList>("/ai/admin/executions?limit=25"), retry: 1,
  });
  const evaluations = useQuery({
    queryKey: ["ai-admin-evaluations"],
    queryFn: () => api<AdminList>("/ai/admin/evaluations"), retry: 1,
  });

  const invalidate = () => {
    for (const key of ["ai-status", "ai-admin-overview", "ai-admin-models",
      "ai-admin-datasets", "ai-admin-executions", "ai-admin-evaluations"]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  };

  const createModel = useMutation({
    mutationFn: () => api("/ai/admin/models", {
      method: "POST",
      body: JSON.stringify({
        name: modelForm.name.trim(), task: modelForm.task.trim(),
        ...(modelForm.description.trim()
          ? { description: modelForm.description.trim() } : {}),
      }),
    }),
    onSuccess: () => {
      setMsg("Model registered. It stays Model Not Trained until trained on a real dataset.");
      setModelForm({ name: "", task: "", description: "" });
      invalidate();
    },
    onError: (e) => setMsg((e as Error).message),
  });

  const uploadDataset = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      form.append("name", datasetForm.name.trim());
      form.append("task", datasetForm.task.trim());
      form.append("source_type", datasetForm.source_type);
      return api("/ai/admin/datasets", { method: "POST", body: form });
    },
    onSuccess: () => {
      setMsg(datasetForm.source_type === "SYNTHETIC_SMOKE"
        ? "Synthetic smoke dataset uploaded. It can test the pipeline only and cannot be deployed."
        : "Dataset uploaded.");
      invalidate();
    },
    onError: (e) => setMsg((e as Error).message),
  });

  const train = useMutation({
    mutationFn: () => api<AdminRow>("/ai/admin/train", {
      method: "POST",
      body: JSON.stringify({
        dataset_id: trainForm.dataset_id,
        algorithm: trainForm.algorithm.trim(),
      }),
    }),
    onSuccess: (data) => {
      setTrainResult(data);
      setMsg("Training finished. Review the metrics and evaluation status before any deployment.");
      invalidate();
    },
    onError: (e) => setMsg((e as Error).message),
  });

  const overviewPairs = overview.data ? breakdownPairs(overview.data) : [];
  const modelItems = models.data?.items ?? [];
  const datasetItems = datasets.data?.items ?? [];
  const trainPairs = trainResult ? breakdownPairs(trainResult) : [];
  const trainMetrics = trainResult
    ? breakdownPairs(trainResult.metrics ?? trainResult.evaluation) : [];

  return (
    <section aria-labelledby="admin-ai-h">
      <h2 id="admin-ai-h" className="flex items-center gap-2 text-lg font-bold text-[#0A2540]">
        <Bot className="h-5 w-5" aria-hidden /> AI platform</h2>
      <p className="mt-1 text-sm text-[#5B7290]">
        Provider, embedding, model registry, datasets, training and execution
        logs. Statuses are shown exactly as the backend reports them — no
        invented metrics.
      </p>
      {msg && <p className="mt-3 rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}

      <div className="mt-4"><ProviderBanner /></div>
      {status.data && (
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4 text-sm">
            <p className="font-bold text-[#0A2540]">LLM provider</p>
            <p className="mt-1.5 flex flex-wrap items-center gap-2">
              <AiStatusBadge label={status.data.provider?.status_label
                ?? (status.data.ai_configured ? "AI Provider Configured" : "AI Provider Not Configured")} />
              <span>{status.data.provider?.provider ?? "—"}
                {status.data.provider?.model ? ` · ${status.data.provider.model}` : ""}</span>
            </p>
          </div>
          <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4 text-sm">
            <p className="font-bold text-[#0A2540]">Embeddings</p>
            <p className="mt-1.5 flex flex-wrap items-center gap-2">
              <AiStatusBadge label={status.data.embedding?.status_label} />
              <span>{status.data.embedding?.provider ?? "—"}
                {status.data.embedding?.model ? ` · ${status.data.embedding.model}` : ""}
                {status.data.embedding?.dimension != null
                  && ` · ${status.data.embedding.dimension} dimensions`}</span>
            </p>
          </div>
        </div>
      )}

      <h3 className="mt-8 font-bold text-[#0A2540]">Overview</h3>
      <div className="mt-3">
        <SectionQuery query={overview}>
          {overviewPairs.length === 0
            ? <EmptyState title="No AI overview stats yet"
                body="Stats appear once the assistant, documents or models are used." />
            : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {overviewPairs.map(([k, v]) => (
                  <div key={k} className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
                    <p className="text-2xl font-extrabold text-[#0A2540]">{v}</p>
                    <p className="mt-1 text-sm capitalize text-[#5B7290]">{k}</p>
                  </div>
                ))}
              </div>)}
        </SectionQuery>
      </div>

      <h3 className="mt-8 font-bold text-[#0A2540]">Model registry</h3>
      <div className="mt-3">
        <SectionQuery query={models}>
          <DataTable
            headers={["Name", "Task", "Version", "Status", "Metrics"]}
            emptyTitle="No models registered"
            emptyBody="Register a model below. Until it is trained on a real dataset it remains Model Not Trained."
            rows={modelItems.map((m) => [
              <strong key="n">{cell(m, ["name"])}</strong>,
              cell(m, ["task"]),
              cell(m, ["version"]),
              <span key="s" className="flex flex-wrap gap-1.5">
                <AiStatusBadge label={fmtScalar(m.status_label) ?? fmtScalar(m.status)} />
              </span>,
              metricsText(m),
            ])} />
        </SectionQuery>
      </div>
      <form className="mt-4 grid gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-5 sm:grid-cols-3"
        onSubmit={(e) => { e.preventDefault(); createModel.mutate(); }}>
        <Field label="Model name">
          <Input required value={modelForm.name}
            onChange={(e) => setModelForm({ ...modelForm, name: e.target.value })}
            placeholder="e.g. performance-predictor" /></Field>
        <Field label="Task">
          <Input required value={modelForm.task}
            onChange={(e) => setModelForm({ ...modelForm, task: e.target.value })}
            placeholder="e.g. performance_prediction" /></Field>
        <Field label="Description (optional)">
          <Textarea rows={1} value={modelForm.description}
            onChange={(e) => setModelForm({ ...modelForm, description: e.target.value })} /></Field>
        <Button type="submit" disabled={createModel.isPending}>
          {createModel.isPending ? "Registering…" : "Register model"}</Button>
      </form>

      <h3 className="mt-8 font-bold text-[#0A2540]">Datasets</h3>
      <div className="mt-3">
        <SectionQuery query={datasets}>
          <DataTable
            headers={["Name", "Task", "Source", "Rows", "Status", "Uploaded"]}
            emptyTitle="No datasets uploaded"
            emptyBody="Upload a real CSV dataset below. Without one, models stay Dataset Required."
            rows={datasetItems.map((d) => [
              <strong key="n">{cell(d, ["name", "filename"])}</strong>,
              cell(d, ["task"]),
              <span key="src" className="flex flex-wrap gap-1.5">
                {fmtScalar(d.source_type) === "SYNTHETIC_SMOKE"
                  ? <Badge tone="amber">SYNTHETIC_SMOKE</Badge>
                  : <Badge>{cell(d, ["source_type"])}</Badge>}
              </span>,
              cell(d, ["row_count", "rows", "records"]),
              <AiStatusBadge key="st" label={fmtScalar(d.status_label) ?? fmtScalar(d.status)} />,
              d.created_at ? fmtDate(fmtScalar(d.created_at)) : "—",
            ])} />
        </SectionQuery>
      </div>
      <form className="mt-4 grid gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-5 sm:grid-cols-3"
        onSubmit={(e) => e.preventDefault()}>
        <Field label="Dataset name">
          <Input required value={datasetForm.name}
            onChange={(e) => setDatasetForm({ ...datasetForm, name: e.target.value })} /></Field>
        <Field label="Task">
          <Input required value={datasetForm.task}
            onChange={(e) => setDatasetForm({ ...datasetForm, task: e.target.value })}
            placeholder="e.g. performance_prediction" /></Field>
        <Field label="Source type">
          <Select value={datasetForm.source_type}
            onChange={(e) => setDatasetForm({ ...datasetForm, source_type: e.target.value })}>
            <option value="REAL">REAL — real platform data</option>
            <option value="SYNTHETIC_SMOKE">SYNTHETIC_SMOKE — pipeline test only</option>
          </Select></Field>
        {datasetForm.source_type === "SYNTHETIC_SMOKE" && (
          <p className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 sm:col-span-3" role="alert">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            Synthetic smoke data only tests that the training pipeline runs.
            A model trained on it cannot be deployed and its metrics must
            never be presented as real performance.
          </p>)}
        <Field label="CSV file">
          <Input type="file" accept=".csv,text/csv" aria-label="Upload dataset CSV"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                if (!datasetForm.name.trim() || !datasetForm.task.trim()) {
                  setMsg("Enter a dataset name and task before choosing the CSV file.");
                } else {
                  uploadDataset.mutate(file);
                }
              }
              e.target.value = "";
            }} /></Field>
        {uploadDataset.isPending && (
          <p className="text-sm text-[#5B7290]" role="status">Uploading dataset…</p>)}
      </form>

      <h3 className="mt-8 font-bold text-[#0A2540]">Train a model</h3>
      <form className="mt-3 grid gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-5 sm:grid-cols-3"
        onSubmit={(e) => { e.preventDefault(); if (trainForm.dataset_id) train.mutate(); }}>
        <Field label="Dataset">
          <Select required value={trainForm.dataset_id}
            onChange={(e) => setTrainForm({ ...trainForm, dataset_id: e.target.value })}>
            <option value="">Select a dataset</option>
            {datasetItems.map((d) => (
              <option key={String(d.id)} value={String(d.id ?? "")}>
                {cell(d, ["name", "filename"])}
                {fmtScalar(d.source_type) ? ` (${fmtScalar(d.source_type)})` : ""}
              </option>
            ))}
          </Select></Field>
        <Field label="Algorithm">
          <Input required value={trainForm.algorithm} list="ai-algorithms"
            onChange={(e) => setTrainForm({ ...trainForm, algorithm: e.target.value })} />
          <datalist id="ai-algorithms">
            <option value="ridge" />
            <option value="linear" />
            <option value="linear_regression" />
          </datalist></Field>
        <div className="flex items-end">
          <Button type="submit" disabled={train.isPending || !trainForm.dataset_id}>
            {train.isPending ? "Training…" : "Train model"}</Button>
        </div>
        <p className="text-xs text-[#5B7290] sm:col-span-3">
          Training on a SYNTHETIC_SMOKE dataset only smoke-tests the pipeline —
          the resulting model cannot be deployed. Real deployment needs a REAL
          dataset and a completed evaluation.
        </p>
      </form>
      {trainResult && (
        <div className="mt-3 rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4 text-sm" role="status">
          <p className="flex flex-wrap items-center gap-2 font-bold text-[#0A2540]">
            Training result
            <AiStatusBadge label={fmtScalar(trainResult.status_label)
              ?? fmtScalar(trainResult.status)} />
          </p>
          {trainMetrics.length > 0 && (
            <p className="mt-1.5">Metrics: {trainMetrics.map(([k, v]) => `${k}: ${v}`).join(" · ")}</p>)}
          {trainPairs.filter(([k]) => !["status", "status label"].includes(k)).length > 0 && (
            <ul className="mt-1.5 space-y-0.5 text-[#5B7290]">
              {trainPairs
                .filter(([k]) => !["status", "status label"].includes(k))
                .map(([k, v]) => <li key={k} className="capitalize">{k}: {v}</li>)}
            </ul>)}
        </div>
      )}

      <h3 className="mt-8 font-bold text-[#0A2540]">Evaluations</h3>
      <div className="mt-3">
        <SectionQuery query={evaluations}>
          <DataTable
            headers={["Model", "Dataset", "Status", "Metrics", "When"]}
            emptyTitle="No evaluations yet"
            emptyBody="Evaluations appear after a model is trained. Until then: Model Evaluation Pending."
            rows={(evaluations.data?.items ?? []).map((ev) => [
              cell(ev, ["model_name", "model", "model_id"]),
              cell(ev, ["dataset_name", "dataset", "dataset_id"]),
              <AiStatusBadge key="st" label={fmtScalar(ev.status_label) ?? fmtScalar(ev.status)} />,
              metricsText(ev),
              ev.created_at ? fmtDate(fmtScalar(ev.created_at)) : "—",
            ])} />
        </SectionQuery>
      </div>

      <h3 className="mt-8 font-bold text-[#0A2540]">Execution log</h3>
      <div className="mt-3">
        <SectionQuery query={executions}>
          <DataTable
            headers={["When", "Feature", "Mode", "Status", "Provider / model", "Latency"]}
            emptyTitle="No AI executions yet"
            emptyBody="Assistant chats, drafts and other AI calls will be logged here."
            rows={(executions.data?.items ?? []).map((ex) => [
              ex.created_at ? fmtDate(fmtScalar(ex.created_at)) : "—",
              cell(ex, ["feature", "kind", "task", "intent", "operation"]),
              <span key="m" className="flex flex-wrap gap-1.5">
                {fmtScalar(ex.mode) === "llm"
                  ? <Badge>LLM</Badge>
                  : fmtScalar(ex.mode)
                    ? <Badge tone="amber">{fmtScalar(ex.mode)!.replaceAll("_", " ")}</Badge>
                    : "—"}
              </span>,
              <AiStatusBadge key="st" label={fmtScalar(ex.status_label) ?? fmtScalar(ex.status)} />,
              [fmtScalar(ex.provider), fmtScalar(ex.model)].filter(Boolean).join(" · ") || "—",
              fmtScalar(ex.latency_ms) ? `${fmtScalar(ex.latency_ms)} ms` : "—",
            ])} />
        </SectionQuery>
      </div>
    </section>
  );
}
