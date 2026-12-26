"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Copy } from "lucide-react";
import { api, LEVELS } from "@/lib/api";
import { breakdownPairs, type TeacherDraft, type TeacherInsights } from "@/lib/ai";
import { ModeBadge } from "@/components/ai-shared";
import { Badge, Button, Field, Input, Select, Spinner, Textarea } from "@/components/ui";

const DRAFT_KINDS = [
  { value: "lesson_outline", label: "Lesson outline" },
  { value: "course_description", label: "Course description" },
  { value: "quiz_questions", label: "Quiz questions" },
  { value: "announcement", label: "Announcement" },
];

function InsightsBlock({ title, value }: { title: string; value: unknown }) {
  if (value === null || value === undefined) return null;
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <p className="mt-2 text-sm text-[#5B7290]">{title}: no data yet.</p>;
    }
    return (
      <div className="mt-3">
        <p className="text-sm font-semibold text-[#0A2540]">{title}</p>
        <ul className="mt-1.5 space-y-1.5 text-sm">
          {value.slice(0, 8).map((row, i) => {
            const pairs = breakdownPairs(row);
            return (
              <li key={i} className="rounded-lg bg-[#F5F9FF] px-3 py-2">
                {pairs.length > 0
                  ? pairs.map(([k, v]) => `${k}: ${v}`).join(" · ")
                  : String(row)}
              </li>
            );
          })}
        </ul>
      </div>
    );
  }
  const pairs = breakdownPairs(value);
  if (pairs.length === 0) return null;
  return (
    <div className="mt-3">
      <p className="text-sm font-semibold text-[#0A2540]">{title}</p>
      <ul className="mt-1.5 space-y-1 text-sm">
        {pairs.map(([k, v]) => (
          <li key={k} className="flex justify-between gap-4 rounded-lg bg-[#F5F9FF] px-3 py-2">
            <span className="capitalize">{k}</span><strong>{v}</strong></li>))}
      </ul>
    </div>
  );
}

export function TeacherAI() {
  const [kind, setKind] = useState("lesson_outline");
  const [topic, setTopic] = useState("");
  const [level, setLevel] = useState("");
  const [language, setLanguage] = useState("en");
  const [draft, setDraft] = useState<TeacherDraft | null>(null);
  const [draftText, setDraftText] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const insights = useQuery({
    queryKey: ["ai-teacher-insights"],
    queryFn: () => api<TeacherInsights>("/ai/teacher/insights"),
    retry: 1,
  });

  const generate = useMutation({
    mutationFn: () => api<TeacherDraft>("/ai/teacher/draft", {
      method: "POST",
      body: JSON.stringify({
        kind,
        topic: topic.trim(),
        ...(level ? { level } : {}),
        language,
      }),
    }),
    onSuccess: (data) => {
      setDraft(data);
      setDraftText(data.draft ?? "");
      setMsg(null);
    },
    onError: (e) => setMsg((e as Error).message),
  });

  const copyDraft = async () => {
    try {
      await navigator.clipboard.writeText(draftText);
      setMsg("Draft copied to clipboard.");
    } catch {
      setMsg("Copy failed — select the draft text and copy it manually.");
    }
  };

  return (
    <section className="mt-10" aria-labelledby="teacher-ai-h">
      <h2 id="teacher-ai-h" className="flex items-center gap-2 text-lg font-bold text-[#0A2540]">
        <Bot className="h-5 w-5" aria-hidden /> AI teaching tools</h2>
      <p className="mt-1 text-sm text-[#5B7290]">
        Draft teaching material and see aggregate insights for your own
        students. <Link href="/expert/ai-assistant" className="font-semibold text-[#0B5ED7] hover:underline">
          Open the AI Assistant →</Link>
      </p>

      <div className="mt-4 grid items-start gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#DCE8F7] bg-white p-5"
          aria-labelledby="draft-h">
          <h3 id="draft-h" className="font-bold text-[#0A2540]">AI drafting</h3>
          <p className="mt-1 text-sm text-[#5B7290]">
            Drafts are starting points only — review and edit before use with
            students.
          </p>
          <form className="mt-4 grid gap-3 sm:grid-cols-2"
            onSubmit={(e) => { e.preventDefault(); if (topic.trim()) generate.mutate(); }}>
            <Field label="Draft type">
              <Select value={kind} onChange={(e) => setKind(e.target.value)}>
                {DRAFT_KINDS.map((k) => (
                  <option key={k.value} value={k.value}>{k.label}</option>))}
              </Select></Field>
            <Field label="Topic">
              <Input required value={topic} onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. Quadratic equations" /></Field>
            <Field label="Academic level (optional)">
              <Select value={level} onChange={(e) => setLevel(e.target.value)}>
                <option value="">Any level</option>
                {LEVELS.map((l) => (
                  <option key={l.code} value={l.code}>{l.label}</option>))}
              </Select></Field>
            <Field label="Language">
              <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                <option value="en">English</option>
                <option value="ur">اردو</option>
                <option value="auto">Auto</option>
              </Select></Field>
            <Button type="submit" disabled={generate.isPending || !topic.trim()}>
              {generate.isPending ? "Drafting…" : "Generate draft"}</Button>
          </form>

          {msg && <p className="mt-3 rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}

          {draft && (
            <div className="mt-4 border-t border-[#DCE8F7] pt-4">
              <p className="flex flex-wrap items-center gap-2">
                <ModeBadge mode={draft.mode} />
                {draft.label && <Badge tone="amber">{draft.label}</Badge>}
                {draft.provider_status && (
                  <Badge tone="grey">{draft.provider_status.replaceAll("_", " ")}</Badge>)}
              </p>
              <p className="mt-2 text-sm font-semibold text-amber-900">
                Review before use — check facts, level and wording yourself.
              </p>
              <Field label="Draft (editable)">
                <Textarea rows={12} value={draftText} dir="auto"
                  onChange={(e) => setDraftText(e.target.value)} /></Field>
              <Button variant="outline" className="mt-2" onClick={() => void copyDraft()}
                disabled={!draftText}>
                <Copy className="h-4 w-4" aria-hidden /> Copy draft</Button>
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-[#DCE8F7] bg-white p-5"
          aria-labelledby="insights-h">
          <h3 id="insights-h" className="font-bold text-[#0A2540]">Student insights</h3>
          <p className="mt-1 text-sm text-[#5B7290]">
            Aggregates for your own students only.
          </p>
          {insights.isLoading && <Spinner label="Loading insights…" />}
          {insights.isError && (
            <p className="mt-2 text-sm text-red-700" role="alert">
              Insights unavailable: {(insights.error as Error).message}</p>)}
          {insights.data && (
            <>
              <p className="mt-3 rounded-xl bg-[#F5F9FF] p-3 text-sm">
                Students: <strong className="text-[#0A2540]">
                  {insights.data.students_count ?? 0}</strong>
              </p>
              <InsightsBlock title="Course progress" value={insights.data.course_progress} />
              <InsightsBlock title="Assessment averages" value={insights.data.assessment_averages} />
              {insights.data.note && (
                <p className="mt-3 text-xs text-[#5B7290]">{insights.data.note}</p>)}
            </>
          )}
        </section>
      </div>
    </section>
  );
}
