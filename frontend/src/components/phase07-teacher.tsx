"use client";
/** Phase 07 teacher AI controls: per-course knowledge documents for the AI
 * Teaching Assistant, course AI instructions, assignment AI policies,
 * aggregate FAQs and aggregate usage. Teachers never see individual
 * student conversations here — aggregates only. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BarChart3, BookOpen, FileUp, HelpCircle, RefreshCw, ShieldCheck,
  Trash2,
} from "lucide-react";
import { Badge, Button, EmptyState, Field, Input, Select, Spinner, Textarea } from "@/components/ui";
import { EmptyNote, SectionCard, StatCard } from "@/components/role-shell";
import { lms, type Assignment, type Course } from "@/lib/phase06";
import {
  aggregatePairs, itemsOf, p7, p7del, p7ErrorMessage, p7patch, p7post,
  p7put, prettyKey,
  type CourseAiSettings, type FaqItem, type FaqThreshold, type KnowledgeDoc,
} from "@/lib/phase07";

const AI_POLICIES: { value: string; label: string; hint: string }[] = [
  { value: "concepts_only", label: "Concepts only (guidance)",
    hint: "Hints and explanations; no completed answers." },
  { value: "allowed", label: "AI help allowed",
    hint: "Students may use the assistant freely for this assignment." },
  { value: "not_allowed", label: "AI help not allowed",
    hint: "The assistant refuses assignment-specific help." },
];

function Notice({ msg, error }: { msg?: string | null; error?: unknown }) {
  if (error)
    return <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{p7ErrorMessage(error)}</p>;
  if (msg)
    return <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900" role="status">{msg}</p>;
  return null;
}

function AggregateList({ data, empty }: { data: unknown; empty: string }) {
  const pairs = aggregatePairs(data).slice(0, 40);
  if (!pairs.length) return <EmptyNote>{empty}</EmptyNote>;
  return (
    <dl className="grid gap-2 sm:grid-cols-2">
      {pairs.map(([k, v], i) => (
        <div key={`${k}-${i}`}
          className="flex items-start justify-between gap-3 rounded-xl bg-[#F5F9FF] px-3.5 py-2.5 text-sm">
          <dt className="min-w-0 font-medium text-[#47617f]">{k}</dt>
          <dd className="shrink-0 font-bold text-[#0F2A44]">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function TeacherAiAssistant() {
  const qc = useQueryClient();
  const [selectedCourseId, setSelectedCourseId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [instructionsDraft, setInstructionsDraft] = useState<string | null>(null);
  const [enabledDraft, setEnabledDraft] = useState<boolean | null>(null);
  const [docTitle, setDocTitle] = useState("");
  const [policies, setPolicies] = useState<Record<string, string>>({});

  const courses = useQuery({
    queryKey: ["lms-teacher-courses"],
    queryFn: () => lms<{ items: Course[] }>("/courses/mine"), retry: 1,
  });
  const courseItems = courses.data?.items ?? [];
  const courseId = selectedCourseId || courseItems[0]?.id || "";

  const knowledge = useQuery({
    queryKey: ["phase07-teacher-knowledge", courseId],
    queryFn: () => p7<{ items?: KnowledgeDoc[] } | KnowledgeDoc[]>(
      `/teacher/courses/${courseId}/knowledge`),
    enabled: !!courseId, retry: 1,
  });
  const settings = useQuery({
    queryKey: ["phase07-teacher-ai-settings", courseId],
    queryFn: () => p7<CourseAiSettings>(
      `/teacher/courses/${courseId}/ai-settings`),
    enabled: !!courseId, retry: 1,
  });
  const faq = useQuery({
    queryKey: ["phase07-teacher-faq", courseId],
    queryFn: () => p7<{ items?: FaqItem[]; threshold?: FaqThreshold; note?: string }
      | FaqItem[]>(`/teacher/courses/${courseId}/faq`),
    enabled: !!courseId, retry: 1,
  });
  const usage = useQuery({
    queryKey: ["phase07-teacher-usage", courseId],
    queryFn: () => p7<Record<string, unknown>>(
      `/teacher/courses/${courseId}/usage`),
    enabled: !!courseId, retry: 1,
  });
  const assignments = useQuery({
    queryKey: ["lms-course-assignments", courseId],
    queryFn: () => lms<{ items: Assignment[] }>(
      `/courses/${courseId}/assignments`),
    enabled: !!courseId, retry: 1,
  });

  const instructions = instructionsDraft
    ?? settings.data?.instructions
    ?? settings.data?.ai_instructions ?? "";

  const ok = (text: string) => { setMsg(text); setErr(null); };
  const fail = (e: unknown) => { setErr(e); setMsg(null); };
  const refreshKnowledge = () => {
    void qc.invalidateQueries(
      { queryKey: ["phase07-teacher-knowledge", courseId] });
  };

  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      if (docTitle.trim()) form.append("title", docTitle.trim());
      return p7<KnowledgeDoc>(`/teacher/courses/${courseId}/knowledge`,
        { method: "POST", body: form });
    },
    onSuccess: () => {
      ok("Knowledge document uploaded. Indexing status is shown below.");
      setDocTitle(""); refreshKnowledge();
    },
    onError: fail,
  });
  const toggleDoc = useMutation({
    mutationFn: (doc: KnowledgeDoc) => p7patch(
      `/teacher/knowledge/${doc.id}`,
      { ai_accessible: !(doc.ai_accessible ?? doc.is_ai_accessible ?? true) }),
    onSuccess: () => { ok("AI access updated for that document."); refreshKnowledge(); },
    onError: fail,
  });
  const deleteDoc = useMutation({
    mutationFn: (id: string) => p7del(`/teacher/knowledge/${id}`),
    onSuccess: () => { ok("Knowledge document deleted."); refreshKnowledge(); },
    onError: fail,
  });
  const reindexDoc = useMutation({
    mutationFn: (id: string) => p7post(`/teacher/knowledge/${id}/reindex`),
    onSuccess: () => { ok("Re-indexing started for that document."); refreshKnowledge(); },
    onError: fail,
  });
  const reindexCourse = useMutation({
    mutationFn: () => p7post(`/teacher/courses/${courseId}/reindex-course`),
    onSuccess: () => {
      ok("Course content re-indexing started. Lesson material will refresh in the assistant's sources.");
      refreshKnowledge();
    },
    onError: fail,
  });
  const saveSettings = useMutation({
    mutationFn: () => p7put(`/teacher/courses/${courseId}/ai-settings`,
      { instructions: instructions.trim(),
        enabled: enabledDraft ?? settings.data?.enabled ?? true }),
    onSuccess: () => {
      ok("Course AI instructions saved.");
      void qc.invalidateQueries(
        { queryKey: ["phase07-teacher-ai-settings", courseId] });
    },
    onError: fail,
  });
  const savePolicy = useMutation({
    mutationFn: ({ id, policy }: { id: string; policy: string }) =>
      p7put(`/teacher/assignments/${id}/ai-policy`, { policy }),
    onSuccess: () => ok("Assignment AI policy saved."),
    onError: fail,
  });

  const docs = itemsOf(knowledge.data);
  const faqItems = itemsOf(faq.data as { items?: FaqItem[] } | FaqItem[]);
  const faqMeta = !Array.isArray(faq.data) ? faq.data : undefined;
  const assignmentItems = assignments.data?.items ?? [];
  const busy = upload.isPending || toggleDoc.isPending || deleteDoc.isPending
    || reindexDoc.isPending || reindexCourse.isPending;

  return (
    <div className="min-w-0 space-y-6">
      <Notice msg={msg} error={err} />

      <SectionCard title="Course"
        subtitle="AI knowledge, instructions and policies apply per course.">
        {courses.isLoading && <Spinner label="Loading your courses…" />}
        {courses.isError && <Notice error={courses.error} />}
        {courses.data && courseItems.length === 0 && (
          <EmptyState title="No courses yet"
            body="Create a course first, then add AI knowledge documents for it here." />)}
        {courseItems.length > 0 && (
          <div className="max-w-xl">
            <Field label="Select a course">
              <Select value={courseId} aria-label="Select a course"
                onChange={(e) => {
                  setSelectedCourseId(e.target.value);
                  setInstructionsDraft(null);
                  setEnabledDraft(null);
                  setMsg(null); setErr(null);
                }}>
                {courseItems.map((c) => (
                  <option key={c.id} value={c.id}>{c.title}</option>))}
              </Select>
            </Field>
          </div>)}
      </SectionCard>

      {courseId && (
        <>
          <SectionCard title="AI Knowledge Documents"
            subtitle="Documents the AI Teaching Assistant may cite when answering students in this course."
            action={
              <Button variant="outline" disabled={reindexCourse.isPending}
                onClick={() => reindexCourse.mutate()}>
                <RefreshCw className="h-4 w-4" aria-hidden />
                {reindexCourse.isPending ? "Re-indexing…" : "Re-index course content"}
              </Button>}>
            <form className="grid gap-3 sm:grid-cols-2"
              onSubmit={(e) => e.preventDefault()}>
              <Field label="Document title (optional)">
                <Input value={docTitle}
                  onChange={(e) => setDocTitle(e.target.value)}
                  placeholder="e.g. Week 3 lecture notes" />
              </Field>
              <Field label="Upload a document (PDF, TXT, Markdown, PPTX or DOCX)">
                <Input type="file"
                  accept=".pdf,.txt,.md,.markdown,.pptx,.docx,application/pdf,text/plain,text/markdown"
                  aria-label="Upload knowledge document"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) upload.mutate(file);
                    e.target.value = "";
                  }} />
              </Field>
            </form>
            <p className="mt-2 flex items-center gap-1.5 text-xs text-[#5B7290]">
              <FileUp className="h-3.5 w-3.5" aria-hidden />
              Choosing a file uploads it straight away.
              {upload.isPending && " Uploading and indexing…"}
            </p>

            <div className="mt-5">
              {knowledge.isLoading && <Spinner label="Loading knowledge documents…" />}
              {knowledge.isError && <Notice error={knowledge.error} />}
              {knowledge.data && docs.length === 0 && (
                <EmptyNote>
                  No knowledge documents yet. Upload lecture notes or readings
                  so the assistant can answer from your material with citations.
                </EmptyNote>)}
              <ul className="space-y-2.5">
                {docs.map((doc) => {
                  const accessible = doc.ai_accessible
                    ?? doc.is_ai_accessible ?? true;
                  const statusText = doc.index_status ?? doc.status;
                  return (
                    <li key={doc.id}
                      className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
                      <p className="flex flex-wrap items-center gap-2">
                        <BookOpen className="h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                        <strong className="min-w-0 flex-1 truncate text-sm text-[#0F2A44]">
                          {doc.title ?? doc.original_filename
                            ?? doc.filename ?? "Knowledge document"}
                        </strong>
                        {statusText && (
                          <Badge tone={String(statusText).toLowerCase().includes("fail")
                            ? "red" : "mint"}>
                            {prettyKey(String(statusText))}
                          </Badge>)}
                        <Badge tone={accessible ? "mint" : "grey"}>
                          {accessible ? "AI accessible" : "Hidden from AI"}
                        </Badge>
                      </p>
                      <p className="mt-1 text-xs text-[#5B7290]">
                        {doc.original_filename ?? doc.filename ?? ""}
                        {doc.chunk_count != null
                          ? ` · ${doc.chunk_count} indexed chunks` : ""}
                        {doc.created_at
                          ? ` · added ${new Date(doc.created_at).toLocaleDateString()}` : ""}
                      </p>
                      {doc.error && (
                        <p className="mt-1 text-xs text-red-700" role="alert">
                          {String(doc.error)}
                        </p>)}
                      <p className="mt-3 flex flex-wrap gap-2">
                        <Button variant="outline" className="px-3.5 py-1.5"
                          disabled={busy}
                          aria-pressed={accessible}
                          onClick={() => toggleDoc.mutate(doc)}>
                          {accessible ? "Hide from AI" : "Make AI accessible"}
                        </Button>
                        <Button variant="outline" className="px-3.5 py-1.5"
                          disabled={busy}
                          onClick={() => reindexDoc.mutate(doc.id)}>
                          <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Re-index
                        </Button>
                        <Button variant="ghost"
                          className="px-3.5 py-1.5 text-red-700 hover:bg-red-50"
                          disabled={busy}
                          aria-label={`Delete ${doc.title ?? "knowledge document"}`}
                          onClick={() => deleteDoc.mutate(doc.id)}>
                          <Trash2 className="h-3.5 w-3.5" aria-hidden /> Delete
                        </Button>
                      </p>
                    </li>
                  );
                })}
              </ul>
            </div>
          </SectionCard>

          <SectionCard title="Course AI Instructions"
            subtitle="Guide how the assistant teaches in this course — tone, notation, what to emphasise.">
            {settings.isLoading && <Spinner label="Loading AI settings…" />}
            {settings.isError && <Notice error={settings.error} />}
            <Field label="Instructions for the AI assistant">
              <Textarea rows={4} value={instructions}
                onChange={(e) => setInstructionsDraft(e.target.value)}
                placeholder="e.g. Use the notation from the lecture slides. Prefer worked examples before definitions." />
            </Field>
            <label className="mt-3 flex cursor-pointer items-center gap-2.5 text-sm font-medium text-[#0F2A44]">
              <input type="checkbox"
                checked={enabledDraft ?? settings.data?.enabled ?? true}
                aria-label="AI assistant enabled for this course"
                onChange={(e) => setEnabledDraft(e.target.checked)}
                className="h-4 w-4 accent-[#0077e6]" />
              AI assistant enabled for this course
              <span className="text-xs font-normal text-[#5B7290]">
                (off = students cannot retrieve this course material)
              </span>
            </label>
            <p className="mt-3">
              <Button disabled={saveSettings.isPending}
                onClick={() => saveSettings.mutate()}>
                {saveSettings.isPending ? "Saving…" : "Save instructions"}
              </Button>
            </p>
          </SectionCard>

          <SectionCard title="Assignment AI Policies"
            subtitle="Control how much help the assistant may give on each assignment in this course.">
            {assignments.isLoading && <Spinner label="Loading assignments…" />}
            {assignments.isError && <Notice error={assignments.error} />}
            {assignments.data && assignmentItems.length === 0 && (
              <EmptyNote>
                This course has no assignments yet. Create one in Assignments,
                then set its AI policy here.
              </EmptyNote>)}
            <ul className="space-y-3">
              {assignmentItems.map((a) => {
                const current = policies[a.id]
                  ?? (a as Assignment & { ai_policy?: string }).ai_policy
                  ?? "concepts_only";
                return (
                  <li key={a.id}
                    className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
                    <p className="flex flex-wrap items-center gap-2">
                      <ShieldCheck className="h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                      <strong className="min-w-0 flex-1 text-sm text-[#0F2A44]">
                        {a.title}
                      </strong>
                      <Badge tone="grey">{prettyKey(a.status)}</Badge>
                    </p>
                    <div className="mt-3 grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
                      <Field label="AI policy for this assignment">
                        <Select value={current}
                          aria-label={`AI policy for ${a.title}`}
                          onChange={(e) => setPolicies(
                            (p) => ({ ...p, [a.id]: e.target.value }))}>
                          {AI_POLICIES.map((p) => (
                            <option key={p.value} value={p.value}>
                              {p.label} — {p.hint}
                            </option>))}
                        </Select>
                      </Field>
                      <Button disabled={savePolicy.isPending}
                        onClick={() => savePolicy.mutate(
                          { id: a.id, policy: current })}>
                        Save policy
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </SectionCard>

          <div className="grid items-start gap-6 xl:grid-cols-2">
            <SectionCard title="Frequently Asked Topics"
              subtitle="Aggregated question themes from students in this course.">
              <p className="mb-4 flex items-start gap-2 rounded-xl bg-[#EFF6FF] px-4 py-3 text-xs leading-relaxed text-[#47617f]">
                <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                <span>
                  Privacy: you only see aggregated topics
                  {faqMeta?.threshold
                    ? ` asked by at least ${faqMeta.threshold.min_students} students or ${faqMeta.threshold.min_asks} times in total`
                    : " once enough students have asked about them"}.
                  Individual student conversations are never shown to teachers.
                  {faqMeta?.note ? ` ${faqMeta.note}` : ""}
                </span>
              </p>
              {faq.isLoading && <Spinner label="Loading question themes…" />}
              {faq.isError && <Notice error={faq.error} />}
              {faq.data && faqItems.length === 0 && (
                <EmptyNote>
                  No aggregated question themes yet. They appear once enough
                  students ask the assistant about this course.
                </EmptyNote>)}
              <ul className="space-y-2">
                {faqItems.map((item, i) => (
                  <li key={i}
                    className="flex flex-wrap items-center gap-2 rounded-xl bg-[#F5F9FF] px-3.5 py-2.5 text-sm">
                    <span className="min-w-0 flex-1 font-medium text-[#0F2A44]" dir="auto">
                      {item.question ?? item.topic ?? "Question theme"}
                    </span>
                    {item.count != null && <Badge>{item.count} asks</Badge>}
                    {item.student_count != null && (
                      <Badge tone="grey">{item.student_count} students</Badge>)}
                  </li>
                ))}
              </ul>
            </SectionCard>

            <SectionCard title="AI Usage (this course)"
              subtitle="Aggregate assistant usage by your students in this course.">
              {usage.isLoading && <Spinner label="Loading usage…" />}
              {usage.isError && <Notice error={usage.error} />}
              {usage.data && (
                <>
                  <div className="mb-4 grid gap-3 sm:grid-cols-2">
                    <StatCard label="AI requests" icon={BarChart3}
                      value={String(usage.data.total_requests ?? "—")} />
                    <StatCard label="Students using AI" icon={BookOpen}
                      value={String(usage.data.unique_students ?? "—")} />
                  </div>
                  <AggregateList data={usage.data}
                    empty="No AI usage recorded for this course yet." />
                </>)}
            </SectionCard>
          </div>
        </>
      )}
    </div>
  );
}
