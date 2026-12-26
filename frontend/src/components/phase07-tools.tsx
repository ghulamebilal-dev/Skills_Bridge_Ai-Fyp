"use client";
/** Phase 07 AI Study Tools: study material generation (notes / flashcards /
 * summaries / revision plans), AI practice quizzes and learning insights.
 * All content is real API output; generated labels are shown as returned. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BarChart3, BookOpen, CheckCircle2, Download, Layers, Lightbulb,
  RotateCcw, Sparkles, Target, Trash2, TrendingDown, TrendingUp,
  XCircle,
} from "lucide-react";
import { Badge, Button, EmptyState, Field, Input, Select, Spinner, Textarea } from "@/components/ui";
import { EmptyNote, ProgressBar, SectionCard } from "@/components/role-shell";
import { Markdown, CopyButton } from "@/components/phase07-markdown";
import {
  STUDY_TYPES, featureEnabled, itemsOf, p7, p7del, p7ErrorMessage,
  p7post, prettyKey, xpAwardedValue,
  type Citation, type EnrolledCourse, type Flashcard, type InsightsResult,
  type Phase07Status, type PracticeSet, type PracticeSubmission,
  type StudyItem,
} from "@/lib/phase07";

export type ToolKind = "study" | "practice" | "insights";

export function CitationCards({ citations }: { citations?: Citation[] }) {
  if (!citations?.length) return null;
  return (
    <div className="mt-3 space-y-2" aria-label="Sources">
      <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[#5B7290]">
        <BookOpen className="h-3.5 w-3.5 text-[#0077e6]" aria-hidden /> Sources
      </p>
      {citations.map((c, i) => (
        <article key={c.id ?? i}
          className="rounded-xl border border-[#DCE8F7] bg-[#F5F9FF] px-3.5 py-2.5 text-sm">
          <p className="flex flex-wrap items-center gap-2">
            <strong className="min-w-0 flex-1 text-[#0F2A44]">
              {c.title ?? "Course material"}
            </strong>
            {c.page != null && c.page !== "" && (
              <Badge>Page {String(c.page)}</Badge>)}
            {typeof c.relevance === "number" && (
              <Badge tone="grey">
                {Math.round(c.relevance <= 1 ? c.relevance * 100 : c.relevance)}% match
              </Badge>)}
          </p>
          {c.lesson && <p className="mt-0.5 text-xs font-medium text-[#0077e6]">{c.lesson}</p>}
          {c.excerpt && (
            <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-[#47617f]">
              {c.excerpt}
            </p>)}
        </article>
      ))}
    </div>
  );
}

function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p className="mt-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
      role="alert">{p7ErrorMessage(error)}</p>
  );
}

function CourseSelect({ courses, value, onChange, label = "Course context" }: {
  courses: EnrolledCourse[]; value: string;
  onChange: (v: string) => void; label?: string;
}) {
  return (
    <Field label={label}>
      <Select value={value} onChange={(e) => onChange(e.target.value)}
        aria-label={label}>
        <option value="">General (no course)</option>
        {courses.map((c) => (
          <option key={c.id} value={c.id}>{c.title}</option>))}
      </Select>
    </Field>
  );
}

/* ------------------------------------------------------------- study */

function Flashcards({ cards }: { cards: Flashcard[] }) {
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  if (!cards.length) return null;
  const card = cards[Math.min(index, cards.length - 1)];
  const move = (dir: number) => {
    setIndex((v) => (v + dir + cards.length) % cards.length);
    setFlipped(false);
  };
  return (
    <div className="mt-4">
      <p className="flex items-center gap-2 text-sm font-bold text-[#0F2A44]">
        <Layers className="h-4 w-4 text-[#0077e6]" aria-hidden />
        Flashcards · {Math.min(index, cards.length - 1) + 1} of {cards.length}
      </p>
      <button type="button" onClick={() => setFlipped((v) => !v)}
        aria-label={flipped ? "Show flashcard front" : "Flip flashcard to see the answer"}
        className="sb-navy-bg mt-3 flex min-h-44 w-full flex-col items-center justify-center gap-2 rounded-2xl px-6 py-8 text-center text-white shadow-[0_14px_34px_rgba(4,42,110,0.35)] transition hover:brightness-110 motion-reduce:transition-none">
        <span className="text-[11px] font-bold uppercase tracking-widest text-cyan-300">
          {flipped ? "Answer" : "Question — tap to flip"}
        </span>
        <span className="max-w-xl text-base font-semibold leading-relaxed" dir="auto">
          {flipped ? card.back : card.front}
        </span>
      </button>
      <div className="mt-3 flex items-center justify-between">
        <Button variant="outline" onClick={() => move(-1)}>Previous</Button>
        <span className="text-xs text-[#5B7290]">Tap the card to flip it</span>
        <Button variant="outline" onClick={() => move(1)}>Next</Button>
      </div>
      <ul className="mt-4 grid gap-2 sm:grid-cols-2">
        {cards.map((c, i) => (
          <li key={i} className="rounded-xl border border-[#DCE8F7] bg-[#F5F9FF] p-3 text-sm">
            <p className="font-semibold text-[#0F2A44]" dir="auto">{c.front}</p>
            <p className="mt-1 text-[#47617f]" dir="auto">{c.back}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function downloadMarkdown(item: StudyItem) {
  const lines = [`# ${item.title ?? "Study material"}`, ""];
  if (item.generated_label) lines.push(`_${item.generated_label}_`, "");
  if (item.content_markdown) lines.push(item.content_markdown, "");
  if (item.flashcards?.length) {
    lines.push("## Flashcards", "");
    for (const c of item.flashcards) lines.push(`- **${c.front}** — ${c.back}`);
    lines.push("");
  }
  if (item.citations?.length) {
    lines.push("## Sources", "");
    for (const c of item.citations)
      lines.push(`- ${c.title ?? "Course material"}${c.lesson ? ` · ${c.lesson}` : ""}${c.page != null ? ` · Page ${c.page}` : ""}`);
  }
  const blob = new Blob([lines.join("\n")], { type: "text/markdown" });
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = `${(item.title ?? "study-material").replace(/[^\w-]+/g, "-").toLowerCase()}.md`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 5000);
}

function StudyPanel({ courses, defaultCourseId, presetType }: {
  courses: EnrolledCourse[]; defaultCourseId: string; presetType?: string;
}) {
  const qc = useQueryClient();
  const [type, setType] = useState(presetType ?? "notes");
  const [topic, setTopic] = useState("");
  const [courseId, setCourseId] = useState(defaultCourseId);
  const [lessonId, setLessonId] = useState("");
  const [current, setCurrent] = useState<StudyItem | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const saved = useQuery({
    queryKey: ["phase07-study"],
    queryFn: () => p7<{ items?: StudyItem[] } | StudyItem[]>("/study"),
    retry: 1,
  });
  const savedItems = itemsOf(saved.data);

  const generate = useMutation({
    mutationFn: () => p7post<StudyItem>("/study/generate", {
      type,
      ...(courseId ? { course_id: courseId } : {}),
      ...(lessonId.trim() ? { lesson_id: lessonId.trim() } : {}),
      ...(topic.trim() ? { topic: topic.trim() } : {}),
    }),
    onSuccess: (data) => {
      setCurrent(data); setMsg(null);
      void qc.invalidateQueries({ queryKey: ["phase07-study"] });
      void qc.invalidateQueries({ queryKey: ["phase07-status"] });
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => p7del(`/study/${id}`),
    onSuccess: (_d, id) => {
      setMsg("Saved study material deleted.");
      if (current?.id === id) setCurrent(null);
      void qc.invalidateQueries({ queryKey: ["phase07-study"] });
    },
    onError: (e) => setMsg(p7ErrorMessage(e)),
  });

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0">
        <form className="grid gap-3 sm:grid-cols-2"
          onSubmit={(e) => { e.preventDefault(); generate.mutate(); }}>
          <Field label="What do you want to generate?">
            <Select value={type} onChange={(e) => setType(e.target.value)}
              aria-label="Study material type">
              {STUDY_TYPES.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>))}
            </Select>
          </Field>
          <CourseSelect courses={courses} value={courseId} onChange={setCourseId} />
          <Field label="Topic (optional)">
            <Input value={topic} onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. Object-Oriented Programming" dir="auto" />
          </Field>
          <Field label="Lesson ID (optional)">
            <Input value={lessonId} onChange={(e) => setLessonId(e.target.value)}
              placeholder="Paste a lesson ID to ground it in one lesson" />
          </Field>
          <div className="sm:col-span-2">
            <Button type="submit" disabled={generate.isPending}>
              <Sparkles className="h-4 w-4" aria-hidden />
              {generate.isPending ? "Generating…" : "Generate"}
            </Button>
            {generate.isPending && (
              <span className="ml-3 text-sm text-[#5B7290]" role="status">
                Building your study material from your course content…
              </span>)}
          </div>
        </form>
        <ErrorNote error={generate.error} />
        {msg && <p className="mt-3 text-sm font-medium text-[#0F2A44]" role="status">{msg}</p>}

        {current ? (
          <article className="mt-5 rounded-2xl border border-[#DCE8F7] bg-white p-5">
            <p className="flex flex-wrap items-center gap-2">
              <strong className="min-w-0 flex-1 text-lg text-[#0F2A44]" dir="auto">
                {current.title ?? prettyKey(current.type) ?? "Study material"}
              </strong>
              {current.type && <Badge>{prettyKey(current.type)}</Badge>}
            </p>
            {current.generated_label && (
              <p className="mt-1 text-xs font-medium text-[#5B7290]">
                {current.generated_label}
              </p>)}
            {current.content_markdown && (
              <div className="mt-3 text-[#0F2A44]">
                <Markdown content={current.content_markdown} />
              </div>)}
            {current.flashcards && current.flashcards.length > 0 && (
              <Flashcards cards={current.flashcards} />)}
            {!current.content_markdown && !current.flashcards?.length && (
              <EmptyNote>
                The generator returned no readable content for this request.
                Try a more specific topic or pick a course.
              </EmptyNote>)}
            <CitationCards citations={current.citations} />
            <p className="mt-4 flex flex-wrap gap-2 border-t border-[#EFF6FF] pt-3">
              <Button variant="outline" onClick={() => downloadMarkdown(current)}>
                <Download className="h-4 w-4" aria-hidden /> Download Markdown
              </Button>
              {current.content_markdown && (
                <CopyButton text={current.content_markdown} label="Copy text" />)}
              <Button variant="ghost" className="text-red-700 hover:bg-red-50"
                disabled={remove.isPending}
                onClick={() => remove.mutate(current.id)}>
                <Trash2 className="h-4 w-4" aria-hidden /> Delete
              </Button>
            </p>
          </article>
        ) : (
          <div className="mt-5">
            <EmptyState title="No study material generated yet"
              body="Pick a type and topic above, or open something from your saved list." />
          </div>
        )}
      </div>

      <aside aria-label="Saved study material" className="min-w-0">
        <h3 className="text-sm font-bold text-[#0F2A44]">Saved study material</h3>
        {saved.isLoading && <Spinner label="Loading saved material…" />}
        {saved.isError && <ErrorNote error={saved.error} />}
        {saved.data && savedItems.length === 0 && (
          <p className="mt-2"><EmptyNote>
            Nothing saved yet. Generated notes and flashcards will appear here.
          </EmptyNote></p>)}
        <ul className="mt-3 space-y-2">
          {savedItems.map((item) => (
            <li key={item.id}
              className={`rounded-xl border p-3 text-sm ${current?.id === item.id
                ? "border-[#00c2ff] bg-[#EFF6FF]" : "border-[#DCE8F7] bg-[#F5F9FF]"}`}>
              <button type="button" onClick={() => setCurrent(item)}
                className="block w-full text-left">
                <span className="block font-semibold text-[#0F2A44]" dir="auto">
                  {item.title ?? prettyKey(item.type) ?? "Study material"}
                </span>
                <span className="mt-0.5 block text-xs text-[#5B7290]">
                  {item.type ? prettyKey(item.type) : ""}
                  {item.created_at
                    ? ` · ${new Date(item.created_at).toLocaleDateString()}` : ""}
                </span>
              </button>
              <span className="mt-1 flex gap-1">
                <Button variant="ghost" className="px-2 py-1"
                  onClick={() => downloadMarkdown(item)}>
                  <Download className="h-3.5 w-3.5" aria-hidden /> Download
                </Button>
                <Button variant="ghost" className="px-2 py-1 text-red-700 hover:bg-red-50"
                  disabled={remove.isPending}
                  aria-label={`Delete ${item.title ?? "study material"}`}
                  onClick={() => remove.mutate(item.id)}>
                  <Trash2 className="h-3.5 w-3.5" aria-hidden /> Delete
                </Button>
              </span>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}

/* ---------------------------------------------------------- practice */

function PracticePanel({ courses, defaultCourseId }: {
  courses: EnrolledCourse[]; defaultCourseId: string;
}) {
  const qc = useQueryClient();
  const [topic, setTopic] = useState("");
  const [courseId, setCourseId] = useState(defaultCourseId);
  const [difficulty, setDifficulty] = useState("intermediate");
  const [count, setCount] = useState("5");
  const [qtype, setQtype] = useState("mixed");
  const [set, setSet] = useState<PracticeSet | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<PracticeSubmission | null>(null);

  const generate = useMutation({
    mutationFn: () => p7post<PracticeSet>("/practice/generate", {
      ...(topic.trim() ? { topic: topic.trim() } : {}),
      ...(courseId ? { course_id: courseId } : {}),
      difficulty,
      count: Math.max(1, Math.min(20, Number(count) || 5)),
      type: qtype,
    }),
    onSuccess: (data) => {
      setSet(data); setAnswers({}); setResult(null);
      void qc.invalidateQueries({ queryKey: ["phase07-status"] });
    },
  });
  const submit = useMutation({
    mutationFn: () => p7post<PracticeSubmission>(
      `/practice/${set?.id}/submit`, { answers }),
    onSuccess: (data) => {
      setResult(data);
      void qc.invalidateQueries({ queryKey: ["phase07-context"] });
      void qc.invalidateQueries({ queryKey: ["phase07-insights"] });
    },
  });

  const questions = set?.questions ?? [];
  const resultById = new Map(
    (result?.results ?? []).map((r) => [r.question_id, r]));
  const xp = xpAwardedValue(result?.xp_awarded);

  return (
    <div>
      <p className="rounded-xl border border-cyan-200 bg-[#EFF6FF] px-4 py-3 text-sm text-[#0F2A44]">
        <strong>Practice only.</strong> AI practice questions are for revision
        and are completely separate from your graded course quizzes and
        assignments — they never change your course marks.
      </p>
      <form className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
        onSubmit={(e) => { e.preventDefault(); generate.mutate(); }}>
        <Field label="Topic (optional)">
          <Input value={topic} onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g. Python loops" dir="auto" />
        </Field>
        <CourseSelect courses={courses} value={courseId} onChange={setCourseId} />
        <Field label="Difficulty">
          <Select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}
            aria-label="Practice difficulty">
            <option value="beginner">Beginner</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
          </Select>
        </Field>
        <Field label="Number of questions">
          <Input type="number" min={1} max={20} value={count}
            onChange={(e) => setCount(e.target.value)}
            aria-label="Number of practice questions" />
        </Field>
        <Field label="Question type">
          <Select value={qtype} onChange={(e) => setQtype(e.target.value)}
            aria-label="Practice question type">
            <option value="mixed">Mixed</option>
            <option value="mcq">Multiple choice</option>
            <option value="true_false">True / False</option>
            <option value="short_answer">Short answer</option>
            <option value="conceptual">Conceptual</option>
          </Select>
        </Field>
        <div className="flex items-end">
          <Button type="submit" disabled={generate.isPending}>
            <Target className="h-4 w-4" aria-hidden />
            {generate.isPending ? "Generating…" : "Generate practice quiz"}
          </Button>
        </div>
      </form>
      <ErrorNote error={generate.error} />

      {set && (
        <div className="mt-5">
          <p className="flex flex-wrap items-center gap-2">
            <strong className="text-lg text-[#0F2A44]" dir="auto">
              {set.title ?? "Practice quiz"}
            </strong>
            <Badge tone="amber">Practice — not graded</Badge>
          </p>
          {set.generated_label && (
            <p className="mt-1 text-xs font-medium text-[#5B7290]">
              {set.generated_label}
            </p>)}
          {questions.length === 0 && (
            <p className="mt-3"><EmptyNote>
              No questions were returned. Try another topic or course.
            </EmptyNote></p>)}

          {result && (
            <div className="mt-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-5"
              role="status">
              <p className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <span className="text-2xl font-extrabold text-emerald-900">
                  {result.score_percent != null
                    ? `${Math.round(result.score_percent)}%` : "Submitted"}
                </span>
                {result.correct != null && result.total != null && (
                  <span className="text-sm font-semibold text-emerald-900">
                    {result.correct} of {result.total} correct
                  </span>)}
                {xp != null && xp > 0 && (
                  <Badge tone="mint">+{xp} XP earned</Badge>)}
              </p>
              {result.score_percent != null && (
                <div className="mt-3">
                  <ProgressBar percent={result.score_percent} label="Practice score" />
                </div>)}
              {result.weak_areas && result.weak_areas.length > 0 && (
                <p className="mt-3 flex flex-wrap items-center gap-1.5 text-sm text-emerald-900">
                  <TrendingDown className="h-4 w-4" aria-hidden />
                  <strong>Focus next on:</strong>
                  {result.weak_areas.map((w) => (
                    <Badge key={w} tone="amber">{w}</Badge>))}
                </p>)}
            </div>
          )}

          <ol className="mt-4 space-y-4">
            {questions.map((q, qi) => {
              const r = resultById.get(q.id);
              const type = (q.type ?? "").toLowerCase();
              const options = q.options?.length
                ? q.options
                : type.includes("true") ? ["True", "False"] : [];
              return (
                <li key={q.id}
                  className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
                  <p className="flex flex-wrap items-start gap-2">
                    <span className="min-w-0 flex-1 font-semibold text-[#0F2A44]" dir="auto">
                      {qi + 1}. {q.prompt}
                    </span>
                    {q.type && <Badge tone="grey">{prettyKey(q.type)}</Badge>}
                    {r && (r.correct
                      ? <span className="inline-flex items-center gap-1 text-sm font-bold text-emerald-700">
                          <CheckCircle2 className="h-4 w-4" aria-hidden /> Correct</span>
                      : <span className="inline-flex items-center gap-1 text-sm font-bold text-red-700">
                          <XCircle className="h-4 w-4" aria-hidden /> Not quite</span>)}
                  </p>
                  {options.length > 0 ? (
                    <div className="mt-3 grid gap-2 sm:grid-cols-2" role="radiogroup"
                      aria-label={`Options for question ${qi + 1}`}>
                      {options.map((opt) => {
                        const selected = answers[q.id] === opt;
                        const isCorrect = r?.correct_answer === opt;
                        return (
                          <label key={opt}
                            className={`flex cursor-pointer items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-sm transition motion-reduce:transition-none ${
                              r && isCorrect
                                ? "border-emerald-300 bg-emerald-50 font-semibold text-emerald-900"
                                : selected
                                  ? "border-[#00c2ff] bg-[#EFF6FF] font-semibold text-[#0F2A44]"
                                  : "border-[#DCE8F7] bg-[#F5F9FF] text-[#47617f] hover:border-[#00c2ff]"}`}>
                            <input type="radio" name={`practice-${q.id}`}
                              value={opt} checked={selected}
                              disabled={!!result}
                              onChange={() => setAnswers(
                                (a) => ({ ...a, [q.id]: opt }))}
                              className="h-4 w-4 accent-[#0077e6]" />
                            <span dir="auto">{opt}</span>
                          </label>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="mt-3">
                      <Textarea rows={2} value={answers[q.id] ?? ""}
                        disabled={!!result} dir="auto"
                        aria-label={`Your answer to question ${qi + 1}`}
                        placeholder="Write your answer in your own words…"
                        onChange={(e) => setAnswers(
                          (a) => ({ ...a, [q.id]: e.target.value }))} />
                    </div>
                  )}
                  {r && (r.correct_answer || r.explanation) && (
                    <div className="mt-3 rounded-xl bg-[#F5F9FF] px-4 py-3 text-sm text-[#47617f]">
                      {r.correct_answer && (
                        <p><strong className="text-[#0F2A44]">Correct answer:</strong>{" "}
                          <span dir="auto">{r.correct_answer}</span></p>)}
                      {r.explanation && (
                        <p className="mt-1" dir="auto">{r.explanation}</p>)}
                    </div>
                  )}
                </li>
              );
            })}
          </ol>

          {questions.length > 0 && !result && (
            <>
              <ErrorNote error={submit.error} />
              <p className="mt-4 flex flex-wrap items-center gap-3">
                <Button disabled={submit.isPending
                  || Object.keys(answers).length === 0}
                  onClick={() => submit.mutate()}>
                  {submit.isPending ? "Checking…" : "Submit practice answers"}
                </Button>
                <span className="text-xs text-[#5B7290]">
                  {Object.keys(answers).length} of {questions.length} answered
                </span>
              </p>
            </>
          )}
          {result && (
            <p className="mt-4">
              <Button variant="outline" onClick={() => {
                setSet(null); setResult(null); setAnswers({});
              }}>
                <RotateCcw className="h-4 w-4" aria-hidden /> New practice quiz
              </Button>
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------- insights */

function InsightsPanel() {
  const q = useQuery({
    queryKey: ["phase07-insights"],
    queryFn: () => p7<InsightsResult>("/insights"),
    retry: 1,
  });
  if (q.isLoading) return <Spinner label="Analysing your learning activity…" />;
  if (q.isError) return <ErrorNote error={q.error} />;
  const data = q.data ?? {};
  const insights = data.insights ?? [];
  return (
    <div>
      {data.generated_label && (
        <p className="text-xs font-medium text-[#5B7290]">{data.generated_label}</p>)}
      {(data.strengths?.length || data.weak_areas?.length) ? (
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
            <p className="flex items-center gap-2 font-bold text-emerald-900">
              <TrendingUp className="h-4 w-4" aria-hidden /> Your strengths
            </p>
            {data.strengths?.length
              ? <p className="mt-2 flex flex-wrap gap-1.5">
                  {data.strengths.map((s) => <Badge key={s} tone="mint">{s}</Badge>)}
                </p>
              : <p className="mt-2 text-sm text-emerald-900">
                  Keep practising — strengths will show here as you learn.</p>}
          </div>
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
            <p className="flex items-center gap-2 font-bold text-amber-900">
              <TrendingDown className="h-4 w-4" aria-hidden /> Areas to strengthen
            </p>
            {data.weak_areas?.length
              ? <p className="mt-2 flex flex-wrap gap-1.5">
                  {data.weak_areas.map((s) => <Badge key={s} tone="amber">{s}</Badge>)}
                </p>
              : <p className="mt-2 text-sm text-amber-900">
                  No weak areas detected from your recent activity.</p>}
          </div>
        </div>
      ) : null}
      {insights.length === 0
        ? <p className="mt-4"><EmptyNote>
            No insights yet. Complete lessons, quizzes or AI practice and your
            personalised insights will appear here.
          </EmptyNote></p>
        : (
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {insights.map((ins, i) => (
              <article key={i} className="sb-card min-w-0 p-5">
                <p className="flex flex-wrap items-center gap-2">
                  <Lightbulb className="h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
                  <strong className="min-w-0 flex-1 text-[#0F2A44]" dir="auto">
                    {ins.title}
                  </strong>
                  {ins.category && <Badge>{prettyKey(ins.category)}</Badge>}
                </p>
                {ins.detail && (
                  <div className="mt-2 text-[#47617f]">
                    <Markdown content={ins.detail} />
                  </div>)}
                {ins.evidence && (
                  <p className="mt-3 rounded-xl bg-[#F5F9FF] px-3.5 py-2.5 text-xs leading-relaxed text-[#47617f]">
                    <strong className="text-[#0F2A44]">Evidence:</strong>{" "}
                    <span dir="auto">{ins.evidence}</span>
                  </p>)}
              </article>
            ))}
          </div>
        )}
    </div>
  );
}

/* -------------------------------------------------------------- shell */

export function StudyToolsSection({ tool, onToolChange, courses,
  defaultCourseId, presetStudyType, status }: {
  tool: ToolKind;
  onToolChange: (t: ToolKind) => void;
  courses: EnrolledCourse[];
  defaultCourseId: string;
  presetStudyType?: string;
  status?: Phase07Status | null;
}) {
  const tabs: { key: ToolKind; label: string; icon: typeof Sparkles }[] = [
    { key: "study", label: "Study Material", icon: BookOpen },
    { key: "practice", label: "Practice Quiz", icon: Target },
    { key: "insights", label: "Learning Insights", icon: BarChart3 },
  ];
  const enabled = featureEnabled(status,
    tool);
  return (
    <SectionCard id="ai-study-tools" title="AI Study Tools"
      subtitle="Generate notes and flashcards, practise with AI questions, and see insights from your real learning activity.">
      <div role="tablist" aria-label="AI study tools"
        className="mb-5 flex flex-wrap gap-1 rounded-full border border-[#DCE8F7] bg-[#F5F9FF] p-1">
        {tabs.map(({ key, label, icon: Icon }) => (
          <button key={key} type="button" role="tab"
            aria-selected={tool === key} onClick={() => onToolChange(key)}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-sm font-semibold transition motion-reduce:transition-none ${
              tool === key
                ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white shadow-[0_6px_18px_rgba(0,144,255,0.4)]"
                : "text-[#47617f] hover:bg-white"}`}>
            <Icon className="h-4 w-4" aria-hidden /> {label}
          </button>
        ))}
      </div>
      {!enabled
        ? <EmptyNote>
            This AI feature is currently switched off by your administrator.
            Your saved material and conversations are unaffected.
          </EmptyNote>
        : tool === "study"
          ? <StudyPanel key={presetStudyType ?? "study"} courses={courses}
              defaultCourseId={defaultCourseId} presetType={presetStudyType} />
          : tool === "practice"
            ? <PracticePanel courses={courses} defaultCourseId={defaultCourseId} />
            : <InsightsPanel />}
    </SectionCard>
  );
}
