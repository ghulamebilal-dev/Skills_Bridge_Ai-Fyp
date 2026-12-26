"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Target, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { breakdownPairs, fmtScalar, type AdaptiveSession } from "@/lib/ai";
import { AiStatusBadge, ProviderBanner } from "@/components/ai-shared";
import { Badge, Button, ErrorState, Field, Input, Select } from "@/components/ui";

function SummaryBlock({ title, value }: { title: string; value: unknown }) {
  if (value === null || value === undefined) return null;
  // Array of per-topic rows: {topic, correct/answered/accuracy...}
  if (Array.isArray(value) && value.length > 0
    && value.every((v) => v && typeof v === "object")) {
    return (
      <div className="mt-4">
        <h3 className="font-bold text-[#0A2540]">{title}</h3>
        <ul className="mt-2 space-y-2">
          {(value as Record<string, unknown>[]).map((row, i) => {
            const topic = fmtScalar(row.topic ?? row.name ?? row.subject) ?? `Topic ${i + 1}`;
            const rest = breakdownPairs(
              Object.fromEntries(Object.entries(row).filter(
                ([k]) => !["topic", "name", "subject"].includes(k))));
            return (
              <li key={`${topic}-${i}`} className="rounded-xl bg-[#F5F9FF] p-3 text-sm">
                <strong>{topic}</strong>
                {rest.length > 0 && (
                  <span className="block text-[#5B7290]">
                    {rest.map(([k, v]) => `${k}: ${v}`).join(" · ")}
                  </span>)}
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
    <div className="mt-4">
      <h3 className="font-bold text-[#0A2540]">{title}</h3>
      <ul className="mt-2 space-y-1 text-sm">
        {pairs.map(([k, v]) => (
          <li key={k} className="flex justify-between gap-4 rounded-lg bg-[#F5F9FF] px-3 py-2">
            <span className="capitalize">{k}</span><strong>{v}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AdaptiveInner() {
  const [subject, setSubject] = useState("");
  const [topic, setTopic] = useState("");
  const [maxQuestions, setMaxQuestions] = useState("10");
  const [session, setSession] = useState<AdaptiveSession | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const start = useMutation({
    mutationFn: () => api<AdaptiveSession>("/ai/adaptive/sessions", {
      method: "POST",
      body: JSON.stringify({
        ...(subject.trim() ? { subject: subject.trim() } : {}),
        ...(topic.trim() ? { topic: topic.trim() } : {}),
        max_questions: Number(maxQuestions) || 10,
      }),
    }),
    onSuccess: (data) => { setSession(data); setSelected(null); setError(null); },
    onError: (e) => setError((e as Error).message),
  });

  const answer = useMutation({
    mutationFn: () => api<AdaptiveSession>(
      `/ai/adaptive/sessions/${session!.id}/answer`, {
        method: "POST",
        body: JSON.stringify({
          question_id: session!.question!.id,
          selected_option: selected,
        }),
      }),
    onSuccess: (data) => { setSession(data); setSelected(null); setError(null); },
    onError: (e) => setError((e as Error).message),
  });

  const completed = session !== null
    && (session.status?.toLowerCase() === "completed" || !session.question);
  const answered = session?.answered ?? 0;
  const total = session?.total_planned ?? 0;
  const progress = total > 0 ? Math.min(100, Math.round((answered / total) * 100)) : 0;

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <h1 className="flex items-center gap-2 text-3xl font-extrabold text-[#0A2540]">
        <Target className="h-8 w-8" aria-hidden /> Adaptive assessment</h1>
      <p className="mt-1 text-sm text-[#5B7290]">
        Questions adapt to your answers to estimate your ability (theta).
        This uses baseline item parameters, not calibrated — treat the
        estimate as a rough guide, not a certified score.
      </p>
      <div className="mt-4"><ProviderBanner /></div>

      {!session && (
        <form className="mt-6 grid gap-4 rounded-2xl border border-[#DCE8F7] bg-white p-6 sm:grid-cols-3"
          onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
          <Field label="Subject (optional)">
            <Input value={subject} onChange={(e) => setSubject(e.target.value)}
              placeholder="e.g. Mathematics" /></Field>
          <Field label="Topic (optional)">
            <Input value={topic} onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. Algebra" /></Field>
          <Field label="Max questions">
            <Select value={maxQuestions} onChange={(e) => setMaxQuestions(e.target.value)}>
              <option value="5">5</option>
              <option value="10">10</option>
              <option value="15">15</option>
              <option value="20">20</option>
            </Select></Field>
          <div className="sm:col-span-3">
            <Button type="submit" disabled={start.isPending}>
              {start.isPending ? "Starting…" : "Start adaptive session"}</Button>
          </div>
        </form>
      )}

      {error && <div className="mt-4"><ErrorState message={error} /></div>}

      {session && (
        <section className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6"
          aria-label="Adaptive session">
          <p className="flex flex-wrap items-center gap-2 text-sm">
            <AiStatusBadge label={session.status_label} />
            <Badge tone="amber">Baseline item parameters, not calibrated</Badge>
            {session.status && <Badge tone="grey">{session.status.replaceAll("_", " ")}</Badge>}
          </p>
          <p className="mt-3 text-sm text-[#5B7290]" role="status">
            Ability estimate theta:{" "}
            <strong className="text-[#0A2540]">
              {session.theta != null ? session.theta.toFixed(2) : "—"}
              {session.theta_se != null && ` ± ${session.theta_se.toFixed(2)} (SE)`}
            </strong>{" "}
            · baseline item parameters, not calibrated
            {session.calibrated === false && " · calibrated: No"}
          </p>
          <div className="mt-3" aria-label={`Progress ${answered} of ${total} answered`}>
            <div className="h-2.5 overflow-hidden rounded-full bg-[#DCE8F7]">
              <div className="h-full rounded-full bg-[#0B5ED7] transition-all"
                style={{ width: `${completed ? 100 : progress}%` }} />
            </div>
            <p className="mt-1 text-xs text-[#5B7290]">
              {answered} of {total || "—"} questions answered</p>
          </div>

          {session.last_correct !== null && session.last_correct !== undefined && (
            <p className={`mt-3 flex items-center gap-1.5 text-sm font-semibold ${
              session.last_correct ? "text-[#0A2540]" : "text-red-700"}`} role="status">
              {session.last_correct
                ? <><CheckCircle2 className="h-4 w-4" aria-hidden /> Last answer correct.</>
                : <><XCircle className="h-4 w-4" aria-hidden /> Last answer incorrect.</>}
            </p>
          )}

          {!completed && session.question && (
            <form className="mt-5" onSubmit={(e) => {
              e.preventDefault();
              if (selected !== null) answer.mutate();
            }}>
              <p className="flex flex-wrap gap-2">
                {session.question.topic && <Badge>{session.question.topic}</Badge>}
                {session.question.difficulty != null && (
                  <Badge tone="grey">Difficulty: {String(session.question.difficulty)}</Badge>)}
              </p>
              <fieldset className="mt-3">
                <legend className="text-base font-semibold" dir="auto">
                  {session.question.text ?? session.question.prompt ?? "Question"}</legend>
                <div className="mt-3 space-y-2">
                  {(session.question.options ?? []).map((option, i) => (
                    <label key={`${session.question!.id}-${i}`}
                      className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-sm ${
                        selected === i
                          ? "border-[#0B5ED7] bg-[#EFF6FF]"
                          : "border-[#DCE8F7] hover:bg-[#F5F9FF]"}`}>
                      <input type="radio" name="adaptive-option" className="mt-0.5 h-4 w-4 accent-[#0B5ED7]"
                        checked={selected === i} onChange={() => setSelected(i)} />
                      <span dir="auto">{option}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
              <Button type="submit" className="mt-4"
                disabled={selected === null || answer.isPending}>
                {answer.isPending ? "Submitting…" : "Submit answer"}</Button>
            </form>
          )}

          {completed && (
            <div className="mt-5">
              <h2 className="text-lg font-bold text-[#0A2540]">Session complete</h2>
              <p className="mt-1 text-sm text-[#5B7290]">
                Final theta {session.theta != null ? session.theta.toFixed(2) : "—"}
                {session.theta_se != null && ` ± ${session.theta_se.toFixed(2)}`} —
                baseline item parameters, not calibrated, so use this only to
                spot topics to revise.
              </p>
              <SummaryBlock title="Topic performance"
                value={session.summary?.topic_performance} />
              <SummaryBlock title="Knowledge gaps"
                value={session.summary?.gaps ?? session.summary?.knowledge_gaps} />
              {session.summary && (
                <SummaryBlock title="Summary"
                  value={Object.fromEntries(Object.entries(session.summary).filter(
                    ([k]) => !["topic_performance", "gaps", "knowledge_gaps"].includes(k)))} />)}
              <p className="mt-5 flex flex-wrap gap-3">
                <Button onClick={() => { setSession(null); setError(null); }}>
                  Start a new session</Button>
                <Link href="/student/assistant"
                  className="rounded-lg border border-[#0B5ED7] px-4 py-2 text-sm font-semibold text-[#0A2540] hover:bg-[#EFF6FF]">
                  Ask the assistant for a study plan</Link>
              </p>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

export default function AdaptivePage() {
  return (
    <RequireRole roles={["STUDENT"]}>
      <AdaptiveInner />
    </RequireRole>
  );
}
