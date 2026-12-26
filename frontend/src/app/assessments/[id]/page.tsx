"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import type { Assessment, Attempt } from "@/lib/phase2";
import { Badge, Button, ErrorState, Spinner } from "@/components/ui";

function Inner({ id }: { id: string }) {
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<Attempt | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const detail = useQuery({ queryKey: ["assessment", id],
    queryFn: () => api<Assessment>(`/assessments/${id}`) });

  useEffect(() => {
    if (!attempt?.deadline || result) return;
    const tick = () => setSecondsLeft(Math.max(0,
      Math.floor((new Date(attempt.deadline!).getTime() - Date.now()) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [attempt, result]);

  const start = useMutation({
    mutationFn: () => api<Attempt>(`/assessments/${id}/attempts`, { method: "POST" }),
    onSuccess: (data) => { setAttempt(data); setMsg(null); },
    onError: (e) => setMsg((e as Error).message),
  });
  const submit = useMutation({
    mutationFn: () => api<Attempt>(`/assessments/attempts/${attempt!.id}/submit`, {
      method: "POST",
      body: JSON.stringify({ answers: Object.entries(answers).map(
        ([question_id, selected_option_index]) => ({ question_id, selected_option_index })) }) }),
    onSuccess: (data) => setResult(data),
    onError: (e) => setMsg((e as Error).message),
  });

  if (detail.isLoading) return <div className="mx-auto max-w-3xl px-4 py-10"><Spinner /></div>;
  if (detail.isError || !detail.data) return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <ErrorState message={(detail.error as Error)?.message ?? "Assessment not found"} /></div>);
  const a = detail.data;
  const questions = attempt?.assessment?.questions ?? [];

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">{a.title}</h1>
      <p className="mt-1 text-sm text-[#5B7290]">{a.subject_name}
        {a.topic ? ` · ${a.topic}` : ""} · {a.questions_count} questions ·
        {a.duration_minutes} minutes · pass {a.pass_percent}%</p>
      {msg && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800" role="alert">{msg}</p>}

      {!attempt && !result && (
        <div className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6">
          <p className="text-sm text-[#0F2A44]">The timer starts when you begin and is
            enforced by the server. All questions must be answered.</p>
          <Button className="mt-4" onClick={() => start.mutate()} disabled={start.isPending}>
            Start attempt</Button>
        </div>)}

      {attempt && !result && (
        <form className="mt-6 space-y-5" onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
          <p className="sticky top-16 rounded-xl bg-[#EFF6FF] p-3 font-semibold text-[#0A2540]"
            role="timer">
            Time remaining: {secondsLeft != null
              ? `${Math.floor(secondsLeft / 60)}:${String(secondsLeft % 60).padStart(2, "0")}` : "—"}
          </p>
          {questions.map((q, qi) => (
            <fieldset key={q.id} className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
              <legend className="px-1 font-semibold">
                {qi + 1}. {q.prompt} <Badge tone="grey">{q.difficulty}</Badge></legend>
              <div className="mt-2 space-y-2">
                {q.options.map((option, oi) => (
                  <label key={oi} className="flex cursor-pointer items-center gap-2 rounded-lg border border-[#DCE8F7] p-3 text-sm hover:bg-[#F5F9FF]">
                    <input type="radio" name={q.id} checked={answers[q.id] === oi}
                      onChange={() => setAnswers({ ...answers, [q.id]: oi })} />
                    {option}
                  </label>))}
              </div>
            </fieldset>))}
          <Button type="submit" disabled={submit.isPending ||
            Object.keys(answers).length < questions.length}>
            Submit answers ({Object.keys(answers).length}/{questions.length})</Button>
        </form>)}

      {result && (
        <div className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6" role="status">
          <h2 className="text-xl font-bold text-[#0A2540]">
            You scored {result.percent}% {result.passed ? "— passed" : "— keep practising"}</h2>
          <p className="mt-1 text-sm text-[#5B7290]">
            {result.score_points} of {result.max_points} points. XP and topic
            performance have been updated on your dashboard.</p>
          <div className="mt-4 flex gap-3">
            <Link href="/assessments" className="rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white">
              Back to assessments</Link>
            <Link href="/student" className="rounded-lg border border-[#0B5ED7] px-4 py-2 text-sm font-semibold text-[#0A2540]">
              View learning path</Link>
          </div>
        </div>)}
    </div>
  );
}

export default function AssessmentAttemptPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireRole roles={["STUDENT"]}><Inner id={id} /></RequireRole>;
}
