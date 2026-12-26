"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, levelLabel } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, type Assessment, type Attempt } from "@/lib/phase2";
import { Badge, Button, EmptyState, ErrorState, Field, Input, Select, Spinner, Textarea } from "@/components/ui";

interface QuestionDraft { prompt: string; options: string; correct: string; difficulty: string }

export default function AssessmentsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [form, setForm] = useState({ title: "", subject_name: "", topic: "",
    duration_minutes: "30", max_attempts: "1", is_practice: false });
  const [questions, setQuestions] = useState<QuestionDraft[]>([
    { prompt: "", options: "", correct: "0", difficulty: "MEDIUM" }]);
  const list = useQuery({ queryKey: ["assessments", user?.id],
    queryFn: () => api<{ items: Assessment[] }>("/assessments") });
  const mine = useQuery({ queryKey: ["my-attempts"], enabled: user?.role === "STUDENT",
    queryFn: () => api<{ items: Attempt[]; summary: { attempts: number;
      average_percent: number | null; passed: number } }>("/students/me/assessments") });
  const create = useMutation({
    mutationFn: async () => {
      const created = await api<Assessment>("/assessments", { method: "POST",
        body: JSON.stringify({ ...form,
          duration_minutes: Number(form.duration_minutes),
          max_attempts: Number(form.max_attempts),
          questions: questions.map((q) => ({
            prompt: q.prompt,
            options: q.options.split("\n").map((o) => o.trim()).filter(Boolean),
            correct_option_index: Number(q.correct), difficulty: q.difficulty,
            topic: form.topic || undefined })) }) });
      await api(`/assessments/${created.id}/publish`, { method: "POST" });
      return created;
    },
    onSuccess: () => { setMsg("Assessment created and published.");
      void queryClient.invalidateQueries({ queryKey: ["assessments"] }); },
    onError: (e) => setMsg((e as Error).message),
  });

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Assessments</h1>
      <p className="mt-1 text-sm text-[#5B7290]">
        Timed MCQ assessments with real scoring. Correct answers are never sent to
        your browser before you submit.</p>
      {list.isLoading && <Spinner label="Loading assessments…" />}
      {list.isError && <div className="mt-6"><ErrorState message={(list.error as Error).message} /></div>}
      {list.data && list.data.items.length === 0 && (
        <div className="mt-6"><EmptyState title="No assessments yet"
          body="Published assessments will appear here." /></div>)}
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        {list.data?.items.map((a) => (
          <article key={a.id} className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
            <div className="flex flex-wrap gap-1.5">
              <Badge>{a.subject_name}</Badge>
              {a.topic && <Badge tone="grey">{a.topic}</Badge>}
              {a.level_code && <Badge tone="grey">{levelLabel(a.level_code)}</Badge>}
              {!a.is_published && <Badge tone="amber">Draft</Badge>}
              {a.is_practice && <Badge tone="mint">Practice bank</Badge>}
            </div>
            <h2 className="mt-2 font-bold">{a.title}</h2>
            <p className="mt-1 text-sm text-[#5B7290]">{a.questions_count} questions ·
              {a.duration_minutes} minutes · max {a.max_attempts} attempt(s) ·
              pass {a.pass_percent}%</p>
            {user?.role === "STUDENT" && a.is_published && (
              <Link href={`/assessments/${a.id}`}
                className="mt-3 inline-block rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0A2540]">
                Start assessment</Link>)}
            {!user && <Link href="/login" className="mt-3 inline-block text-sm font-semibold text-[#0B5ED7]">
              Log in to attempt</Link>}
          </article>))}
      </div>

      {user?.role === "STUDENT" && mine.data && (
        <section className="mt-10" aria-labelledby="history-h">
          <h2 id="history-h" className="text-lg font-bold text-[#0A2540]">Your attempt history</h2>
          <p className="mt-1 text-sm text-[#5B7290]">{mine.data.summary.attempts} submitted ·
            average {mine.data.summary.average_percent ?? "—"}% ·
            passed {mine.data.summary.passed}</p>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {mine.data.items.map((a) => (
              <li key={a.id} className="flex flex-wrap justify-between gap-2 p-4 text-sm">
                <span className="font-medium">{a.assessment_title}</span>
                <span className="text-[#5B7290]">{a.status}
                  {a.percent != null ? ` · ${a.percent}%` : ""} · {fmtDate(a.submitted_at)}</span>
              </li>))}
            {mine.data.items.length === 0 && <li className="p-4 text-sm text-[#5B7290]">
              No attempts yet.</li>}
          </ul>
        </section>)}

      {(user?.role === "TEACHER" || user?.role === "ADMIN") && (
        <section className="mt-10 rounded-2xl border border-[#DCE8F7] bg-white p-5"
          aria-labelledby="create-h">
          <h2 id="create-h" className="font-bold text-[#0A2540]">Create assessment</h2>
          <form className="mt-4 grid gap-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Title"><Input required value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
              <Field label="Subject"><Input required value={form.subject_name}
                onChange={(e) => setForm({ ...form, subject_name: e.target.value })} /></Field>
              <Field label="Topic"><Input value={form.topic}
                onChange={(e) => setForm({ ...form, topic: e.target.value })} /></Field>
              <Field label="Duration (minutes)"><Input type="number" min={1} value={form.duration_minutes}
                onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })} /></Field>
              <Field label="Max attempts"><Input type="number" min={1} value={form.max_attempts}
                onChange={(e) => setForm({ ...form, max_attempts: e.target.value })} /></Field>
            </div>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={form.is_practice}
                onChange={(e) => setForm({ ...form, is_practice: e.target.checked })} />
              <span>Practice bank assessment — questions may be used in adaptive
                practice sessions with per-answer feedback. Leave unchecked for
                graded assessments (never used adaptively, protecting the answer key).</span>
            </label>
            {questions.map((q, i) => (
              <fieldset key={i} className="grid gap-2 rounded-xl border border-[#DCE8F7] p-3">
                <legend className="px-1 text-sm font-semibold">Question {i + 1}</legend>
                <Field label="Prompt"><Input required value={q.prompt} onChange={(e) =>
                  setQuestions(questions.map((x, j) => j === i ? { ...x, prompt: e.target.value } : x))} /></Field>
                <Field label="Options (one per line)"><Textarea required rows={3} value={q.options}
                  onChange={(e) => setQuestions(questions.map((x, j) =>
                    j === i ? { ...x, options: e.target.value } : x))} /></Field>
                <div className="grid gap-2 sm:grid-cols-2">
                  <Field label="Correct option number (starting at 0)">
                    <Input type="number" min={0} value={q.correct} onChange={(e) =>
                      setQuestions(questions.map((x, j) => j === i ? { ...x, correct: e.target.value } : x))} /></Field>
                  <Field label="Difficulty">
                    <Select value={q.difficulty} onChange={(e) => setQuestions(
                      questions.map((x, j) => j === i ? { ...x, difficulty: e.target.value } : x))}>
                      <option>EASY</option><option>MEDIUM</option><option>HARD</option>
                    </Select></Field>
                </div>
              </fieldset>))}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setQuestions(
                [...questions, { prompt: "", options: "", correct: "0", difficulty: "MEDIUM" }])}>
                Add question</Button>
              <Button type="submit" disabled={create.isPending}>Create & publish</Button>
            </div>
            {msg && <p className="text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}
          </form>
        </section>)}
    </div>
  );
}
