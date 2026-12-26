"use client";
/** Phase 03 student journey components: onboarding wizard, adaptive
 * assessment runner, results/skill analysis, goals & preferences wizard,
 * and the updated student-dashboard journey cards. Real API data only;
 * image numbers from the reference are illustrative and never hardcoded. */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft, ArrowRight, Award, BarChart3, Check, CheckCircle2, Clock,
  GraduationCap, HeartHandshake, Play, Settings2, Target,
  TriangleAlert, Trophy,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  BUDGET_LABELS, CATEGORY_SHORT, LEVEL_LABELS, MODE_LABELS,
  type AssessmentResult, type Attempt, type Journey, type Onboarding,
  type Preferences,
} from "@/lib/phase03";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, ProgressBar, SectionCard,
} from "@/components/role-shell";
import { Notice } from "@/components/phase02";
import { Button, ErrorState, Field, Input, Select, Spinner, } from "@/components/ui";

/* ------------------------------------------------------------ primitives -- */
export function Stepper({ steps, current, onJump }: {
  steps: string[]; current: number; onJump?: (step: number) => void;
}) {
  return (
    <ol className="flex items-start" aria-label="Progress steps">
      {steps.map((label, i) => {
        const n = i + 1;
        const done = n < current;
        const active = n === current;
        return (
          <li key={label} className="relative flex flex-1 flex-col items-center text-center">
            {i > 0 && (
              <span aria-hidden className={`absolute left-[-50%] top-4 h-0.5 w-full ${
                done || active ? "bg-gradient-to-r from-[#0077ff] to-[#00c2ff]" : "bg-[#dce8f7]"}`} />
            )}
            <button type="button" disabled={!onJump || n > current}
              onClick={() => onJump?.(n)} aria-current={active ? "step" : undefined}
              className={`relative z-10 flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold transition motion-reduce:transition-none ${
                active ? "bg-gradient-to-br from-[#0077ff] to-[#00c2ff] text-white shadow-[0_0_14px_rgba(0,150,255,0.55)]"
                : done ? "bg-[#0077e6] text-white"
                : "border border-[#c9def7] bg-white text-[#5b7290]"}`}>
              {done ? <Check className="h-4 w-4" aria-hidden /> : n}
            </button>
            <span className={`mt-1.5 max-w-[7.5rem] text-[11px] font-semibold leading-tight sm:text-xs ${
              active ? "text-[#062a6e]" : "text-[#5b7290]"}`}>{label}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function Ring({ percent, label, size = 110, sub }: {
  percent: number; label: string; size?: number; sub?: string;
}) {
  const pct = Math.max(0, Math.min(100, percent));
  const r = (size - 14) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="flex flex-col items-center text-center">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" role="img"
          aria-label={`${label}: ${Math.round(pct)}%`}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none"
            stroke="#e3eefb" strokeWidth={9} />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none"
            stroke="url(#sbRing)" strokeWidth={9} strokeLinecap="round"
            strokeDasharray={c} strokeDashoffset={c - (pct / 100) * c}
            className="transition-all motion-reduce:transition-none" />
          <defs>
            <linearGradient id="sbRing" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0077ff" />
              <stop offset="100%" stopColor="#00d0a8" />
            </linearGradient>
          </defs>
        </svg>
        <span className="absolute inset-0 flex items-center justify-center text-xl font-extrabold text-[#0f2a44]">
          {Math.round(pct)}%
        </span>
      </div>
      <p className="mt-1 text-sm font-semibold text-[#0f2a44]">{label}</p>
      {sub && <p className="text-xs text-[#5b7290]">{sub}</p>}
    </div>
  );
}

function ChipToggle({ active, onClick, children }: {
  active: boolean; onClick: () => void; children: React.ReactNode;
}) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active}
      className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-medium transition motion-reduce:transition-none ${
        active ? "border-[#0077ff] bg-[#e8f4ff] text-[#062a6e] shadow-[0_0_10px_rgba(0,150,255,0.25)]"
        : "border-[#dce8f7] bg-white text-[#47617f] hover:border-[#00c2ff]"}`}>
      {active && <Check className="h-3.5 w-3.5" aria-hidden />}{children}
    </button>
  );
}

function WizardShell({ title, subtitle, step, total, steps, onJump, children, footer }: {
  title: string; subtitle: string; step: number; total: number;
  steps: string[]; onJump: (n: number) => void;
  children: React.ReactNode; footer: React.ReactNode;
}) {
  return (
    <section className="sb-card relative overflow-hidden p-5 sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-xl font-extrabold text-[#0f2a44]">{title}</h2>
          <p className="mt-0.5 text-sm text-[#5b7290]">{subtitle}</p>
        </div>
        <span className="rounded-full bg-[#eff6ff] px-3 py-1 text-xs font-bold text-[#0077e6]">
          Step {step} of {total}
        </span>
      </div>
      <div className="mt-6"><Stepper steps={steps} current={step} onJump={onJump} /></div>
      <div className="mt-7">{children}</div>
      <div className="mt-8 flex flex-wrap items-center justify-between gap-3">{footer}</div>
    </section>
  );
}

const toggleIn = (list: string[], value: string) =>
  list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

/* ------------------------------------------------------------- onboarding -- */
const ONBOARDING_STEPS = ["Academic Information", "Technical Background",
                          "Learning Interests", "Review & Complete"];

export function OnboardingWizard() {
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["phase03-onboarding"],
    queryFn: () => api<Onboarding>("/phase03/onboarding"), retry: 1 });
  const [form, setForm] = useState<Onboarding | null>(null);
  const [step, setStep] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const seeded = useRef(false);

  useEffect(() => {
    if (q.data && !seeded.current) {
      seeded.current = true;
      setForm(q.data);
      setStep(q.data.status === "COMPLETED" ? 4 : q.data.current_step || 1);
    }
  }, [q.data]);

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Onboarding>("/phase03/onboarding", { method: "PUT", body: JSON.stringify(body) }),
  });
  const complete = useMutation({
    mutationFn: () => api<Onboarding>("/phase03/onboarding/complete", { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["phase03-journey"] });
      router.push("/student/assessment");
    },
    onError: (e) => setError((e as Error).message),
  });

  if (q.isLoading || !form) return <Spinner label="Loading onboarding…" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />;

  const set = (patch: Partial<Onboarding>) => setForm({ ...form, ...patch });
  const payload = (nextStep: number) => ({
    academic_level: form.academic_level, institution: form.institution,
    degree_program: form.degree_program, current_semester: form.current_semester,
    previous_background: form.previous_background,
    relevant_experience: form.relevant_experience,
    technical_skills: form.technical_skills,
    programming_languages: form.programming_languages,
    learning_interests: form.learning_interests, current_step: nextStep,
  });
  const go = async (next: number) => {
    setError(null);
    try {
      const saved = await save.mutateAsync(payload(next));
      setForm(saved); setStep(next);
    } catch (e) { setError((e as Error).message); }
  };
  const stepValid =
    step === 1 ? Boolean(form.academic_level && form.institution &&
                         form.degree_program && form.current_semester)
    : step === 2 ? Object.keys(form.technical_skills).length > 0
    : step === 3 ? form.learning_interests.length > 0
    : true;

  return (
    <WizardShell title="Student Onboarding"
      subtitle="Let's tell us more about you to personalize your learning experience."
      step={step} total={4} steps={ONBOARDING_STEPS}
      onJump={(n) => void go(n)}
      footer={<>
        {step > 1
          ? <Button variant="ghost" onClick={() => void go(step - 1)}>
              <ArrowLeft className="mr-1 inline h-4 w-4" aria-hidden /> Back</Button>
          : <Link href="/student" className={outlineLinkCls}>Skip for Now</Link>}
        {step < 4
          ? <Button disabled={!stepValid || save.isPending} onClick={() => void go(step + 1)}>
              Next Step <ArrowRight className="ml-1 inline h-4 w-4" aria-hidden /></Button>
          : <Button disabled={complete.isPending}
              onClick={async () => { await go(4); complete.mutate(); }}>
              Complete Onboarding <ArrowRight className="ml-1 inline h-4 w-4" aria-hidden /></Button>}
      </>}>
      {error && <div className="mb-4"><Notice tone="error">{error}</Notice></div>}
      {form.status === "COMPLETED" && step === 4 && (
        <div className="mb-4"><Notice tone="success">
          Onboarding is complete. You can review or edit your answers anytime.
        </Notice></div>
      )}

      {step === 1 && (
        <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
          <div>
            <h3 className="font-bold text-[#0f2a44]">Academic Information</h3>
            <p className="mb-4 text-sm text-[#5b7290]">Tell us about your educational background</p>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Current Academic Level">
                <Select value={form.academic_level ?? ""}
                  onChange={(e) => set({ academic_level: e.target.value || null })}>
                  <option value="">Select level</option>
                  {form.options.academic_levels.map((l) => (
                    <option key={l} value={l}>{LEVEL_LABELS[l] ?? l}</option>))}
                </Select>
              </Field>
              <Field label="Institution">
                <Input value={form.institution ?? ""} placeholder="e.g. University of South Asia"
                  onChange={(e) => set({ institution: e.target.value })} />
              </Field>
              <Field label="Degree / Program">
                <Input value={form.degree_program ?? ""} placeholder="e.g. Computer Science"
                  onChange={(e) => set({ degree_program: e.target.value })} />
              </Field>
              <Field label="Current Semester">
                <Select value={form.current_semester ?? ""}
                  onChange={(e) => set({ current_semester: e.target.value || null })}>
                  <option value="">Select semester</option>
                  {["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "Graduated", "Not applicable"]
                    .map((s) => <option key={s} value={`${s} Semester`}>{s} Semester</option>)}
                </Select>
              </Field>
              <Field label="Previous Background">
                <Input value={form.previous_background ?? ""} placeholder="e.g. FSc (Pre-Engineering)"
                  onChange={(e) => set({ previous_background: e.target.value })} />
              </Field>
              <Field label="Relevant Educational Experience">
                <Input value={form.relevant_experience ?? ""} placeholder="Courses, projects, certifications…"
                  onChange={(e) => set({ relevant_experience: e.target.value })} />
              </Field>
            </div>
          </div>
          <img src="/hero-illustration.png" alt="" aria-hidden draggable={false}
            className="hidden h-full max-h-72 w-full rounded-3xl object-cover lg:block" />
        </div>
      )}

      {step === 2 && (
        <div>
          <h3 className="font-bold text-[#0f2a44]">Technical Background</h3>
          <p className="mb-4 text-sm text-[#5b7290]">
            Rate your current experience in each area. This only sets the
            starting difficulty of your assessment.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {form.options.technical_skills.map((skill) => (
              <div key={skill} className="rounded-2xl border border-[#dce8f7] bg-[#f8fbff] p-3.5">
                <p className="mb-2 text-sm font-semibold text-[#0f2a44]">{skill}</p>
                <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={skill}>
                  {form.options.skill_levels.map((level) => (
                    <ChipToggle key={level}
                      active={form.technical_skills[skill] === level}
                      onClick={() => set({ technical_skills: { ...form.technical_skills, [skill]: level } })}>
                      {level}
                    </ChipToggle>
                  ))}
                </div>
                {skill === "Programming Languages" && (
                  <Input className="mt-2.5" placeholder="Languages you know, comma separated"
                    value={form.programming_languages.join(", ")}
                    onChange={(e) => set({ programming_languages:
                      e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {step === 3 && (
        <div>
          <h3 className="font-bold text-[#0f2a44]">Learning Interests</h3>
          <p className="mb-4 text-sm text-[#5b7290]">Select all areas you want to learn.</p>
          <div className="flex flex-wrap gap-2">
            {form.options.interests.map((interest) => (
              <ChipToggle key={interest}
                active={form.learning_interests.includes(interest)}
                onClick={() => set({ learning_interests: toggleIn(form.learning_interests, interest) })}>
                {interest}
              </ChipToggle>
            ))}
          </div>
        </div>
      )}

      {step === 4 && (
        <div className="grid gap-4 md:grid-cols-3">
          {[
            { title: "Academic", step: 1, lines: [
              LEVEL_LABELS[form.academic_level ?? ""] ?? "—",
              form.institution ?? "—", form.degree_program ?? "—",
              form.current_semester ?? "—", form.previous_background ?? ""] },
            { title: "Technical Background", step: 2, lines:
              Object.entries(form.technical_skills).map(([k, v]) => `${k}: ${v}`) },
            { title: "Learning Interests", step: 3, lines: form.learning_interests },
          ].map((card) => (
            <div key={card.title} className="rounded-2xl border border-[#dce8f7] bg-[#f8fbff] p-4">
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-sm font-bold text-[#0f2a44]">{card.title}</h4>
                <button type="button" className="text-xs font-bold text-[#0077e6] hover:underline"
                  onClick={() => void go(card.step)}>Edit</button>
              </div>
              {card.lines.filter(Boolean).length
                ? <ul className="space-y-1 text-sm text-[#47617f]">
                    {card.lines.filter(Boolean).map((l) => <li key={l}>{l}</li>)}
                  </ul>
                : <p className="text-sm text-[#5b7290]">Not filled yet.</p>}
            </div>
          ))}
          <p className="text-sm text-[#5b7290] md:col-span-3">
            Completing onboarding takes you to the adaptive skill assessment.
            You can also skip and return anytime from your dashboard.</p>
        </div>
      )}
    </WizardShell>
  );
}

/* ------------------------------------------------------------- assessment -- */
const DIFFICULTY_STYLE: Record<string, string> = {
  EASY: "bg-emerald-50 text-emerald-700 border-emerald-200",
  MEDIUM: "bg-amber-50 text-amber-700 border-amber-200",
  HARD: "bg-red-50 text-red-700 border-red-200",
};
const fmtClock = (s: number) =>
  `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

export function AssessmentRunner() {
  const router = useRouter();
  const qc = useQueryClient();
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showReview, setShowReview] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const startedRef = useRef(false);

  const current = useQuery({ queryKey: ["phase03-current"],
    queryFn: () => api<{ attempt: Attempt | null }>("/phase03/assessment/current"),
    retry: 1 });
  const bank = useQuery({ queryKey: ["phase03-bank"],
    queryFn: () => api<{ total: number; min_questions: number; max_questions: number }>(
      "/phase03/assessment/bank-info"), retry: 1 });

  useEffect(() => {
    if (current.data?.attempt && !startedRef.current) {
      startedRef.current = true;
      setAttempt(current.data.attempt);
      setElapsed(current.data.attempt.elapsed_seconds);
    }
  }, [current.data]);

  useEffect(() => {
    if (!attempt || attempt.ready_to_submit) return;
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [attempt?.id, attempt?.ready_to_submit]); // eslint-disable-line react-hooks/exhaustive-deps

  const start = useMutation({
    mutationFn: () => api<Attempt>("/phase03/assessment/start", { method: "POST" }),
    onSuccess: (a) => { startedRef.current = true; setAttempt(a); setElapsed(a.elapsed_seconds); },
    onError: (e) => setError((e as Error).message),
  });
  const answer = useMutation({
    mutationFn: () => api<Attempt>("/phase03/assessment/answer", {
      method: "POST",
      body: JSON.stringify({ question_id: attempt!.current_question!.id,
                             selected_option_index: selected }),
    }),
    onSuccess: (a) => {
      setAttempt(a); setSelected(null); setElapsed(a.elapsed_seconds);
      if (a.ready_to_submit) setConfirming(true);
    },
    onError: (e) => setError((e as Error).message),
  });
  const submit = useMutation({
    mutationFn: () => api<AssessmentResult>("/phase03/assessment/submit", { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["phase03-journey"] });
      router.push("/student/assessment/results");
    },
    onError: (e) => setError((e as Error).message),
  });

  if (current.isLoading) return <Spinner label="Loading assessment…" />;
  if (error && !attempt) return <ErrorState message={error} onRetry={() => void current.refetch()} />;

  if (!attempt) {
    return (
      <SectionCard title="Adaptive Skill Assessment"
        subtitle="Computer Science · adapts to your answers in real time">
        <div className="grid items-center gap-6 md:grid-cols-[1fr_240px]">
          <div className="space-y-3 text-sm leading-relaxed text-[#47617f]">
            <p>This is not a fixed quiz. Each answer updates an IRT ability
              estimate (provisional, not yet calibrated) and the next
              question is chosen to match your level across 10 Computer
              Science categories.</p>
            <ul className="list-disc space-y-1 pl-5">
              <li>{bank.data ? `${bank.data.min_questions}–${bank.data.max_questions}` : "15–20"} questions, stopping when the estimate is precise enough</li>
              <li>Progress is saved after every answer — you can leave and resume</li>
              <li>Answered questions can be reviewed but not changed, because they drive the adaptation</li>
              <li>Correct answers are never shown before you submit</li>
            </ul>
            {error && <Notice tone="error">{error}</Notice>}
            <Button disabled={start.isPending} onClick={() => start.mutate()}>
              <Play className="mr-1 inline h-4 w-4" aria-hidden />
              {current.data?.attempt ? "Resume Assessment" : "Start Assessment"}
            </Button>
          </div>
          <img src="/hero-illustration.png" alt="" aria-hidden draggable={false}
            className="hidden h-52 w-full rounded-3xl object-cover md:block" />
        </div>
      </SectionCard>
    );
  }

  const q = attempt.current_question;
  return (
    <section className="sb-card p-5 sm:p-7">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-xl font-extrabold text-[#0f2a44]">
          <Link href="/student" aria-label="Back to dashboard"
            className="rounded-full border border-[#dce8f7] p-1.5 text-[#0077e6] hover:bg-[#eff6ff]">
            <ArrowLeft className="h-4 w-4" aria-hidden /></Link>
          Adaptive Skill Assessment
        </h2>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#c9def7] bg-[#eff6ff] px-3 py-1 text-sm font-bold text-[#062a6e]"
            aria-label={`Elapsed time ${fmtClock(elapsed)}`}>
            <Clock className="h-4 w-4" aria-hidden /> {fmtClock(elapsed)}</span>
          {q && (
            <span className={`rounded-full border px-3 py-1 text-sm font-bold ${DIFFICULTY_STYLE[q.difficulty] ?? ""}`}>
              {q.difficulty.charAt(0) + q.difficulty.slice(1).toLowerCase()}
            </span>
          )}
        </div>
      </div>

      <div className="mt-5">
        <ProgressBar percent={attempt.progress_percent}
          label={`Question ${Math.min(attempt.answered + 1, attempt.max_questions)} of up to ${attempt.max_questions}`} />
      </div>

      {error && <div className="mt-4"><Notice tone="error">{error}</Notice></div>}

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-[1fr_230px]">
        <div>
          {q ? (
            <>
              <p className="text-xs font-bold uppercase tracking-wide text-[#0077e6]">{q.category}</p>
              <div className="mt-2 flex items-start gap-3">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#0077ff] to-[#00c2ff] text-sm font-extrabold text-white">Q</span>
                <h3 className="pt-1 text-lg font-bold text-[#0f2a44]">{q.prompt}</h3>
              </div>
              <div className="mt-5 space-y-2.5" role="radiogroup" aria-label="Answer options">
                {q.options.map((option, i) => (
                  <button key={option} type="button" role="radio"
                    aria-checked={selected === i} onClick={() => setSelected(i)}
                    className={`flex w-full items-center gap-3 rounded-2xl border px-4 py-3 text-left text-sm font-medium transition motion-reduce:transition-none ${
                      selected === i
                        ? "border-[#0077ff] bg-[#e8f4ff] text-[#062a6e] shadow-[0_0_12px_rgba(0,150,255,0.25)]"
                        : "border-[#dce8f7] bg-white text-[#33475f] hover:border-[#00c2ff]"}`}>
                    <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${
                      selected === i ? "border-[#0077ff] bg-[#0077ff] text-white" : "border-[#b9cfe8] text-transparent"}`}>
                      <Check className="h-3 w-3" aria-hidden /></span>
                    {option}
                  </button>
                ))}
              </div>
              {selected === null && (
                <p className="mt-3 text-xs text-[#5b7290]">Select an answer to continue — unanswered questions cannot be submitted.</p>
              )}
            </>
          ) : (
            <Notice tone="success">
              You have answered {attempt.answered} questions and the ability
              estimate is precise enough. Submit to see your results.
            </Notice>
          )}

          {showReview && attempt.answered_items.length > 0 && (
            <div className="mt-6 rounded-2xl border border-[#dce8f7] bg-[#f8fbff] p-4">
              <h4 className="text-sm font-bold text-[#0f2a44]">Previous answers (read-only)</h4>
              <p className="mb-3 text-xs text-[#5b7290]">
                Answers cannot be changed because each one adapted the next question.</p>
              <ol className="space-y-2.5 text-sm text-[#47617f]">
                {attempt.answered_items.map((item) => (
                  <li key={item.sequence}>
                    <span className="font-semibold text-[#0f2a44]">{item.sequence}. {item.prompt}</span>
                    <span className="block text-xs">Your answer: {item.options[item.selected_option_index]} · {item.category}</span>
                  </li>
                ))}
              </ol>
            </div>
          )}

          <div className="mt-7 flex flex-wrap items-center justify-between gap-3">
            <Button variant="ghost" disabled={attempt.answered_items.length === 0}
              onClick={() => setShowReview((v) => !v)}>
              <ArrowLeft className="mr-1 inline h-4 w-4" aria-hidden />
              {showReview ? "Hide Previous" : "Previous"}</Button>
            {q
              ? <Button disabled={selected === null || answer.isPending}
                  onClick={() => answer.mutate()}>
                  Next <ArrowRight className="ml-1 inline h-4 w-4" aria-hidden /></Button>
              : <Button onClick={() => setConfirming(true)}>Submit Assessment</Button>}
          </div>
        </div>

        <aside className="rounded-3xl border border-[#dce8f7] bg-[#f8fbff] p-5 text-center">
          <h4 className="mb-3 text-sm font-bold text-[#0f2a44]">Assessment Progress</h4>
          <Ring percent={attempt.progress_percent} label="" size={120} />
          <p className="mt-2 text-sm font-semibold text-[#0f2a44]">Keep going!</p>
          <p className="text-xs text-[#5b7290]">You&apos;re doing great.</p>
          <p className="mt-3 text-xs text-[#5b7290]">
            {attempt.answered} answered · minimum {attempt.min_questions},
            maximum {attempt.max_questions}</p>
        </aside>
      </div>

      {confirming && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#020b2e]/60 p-4"
          role="dialog" aria-modal="true" aria-labelledby="submit-title">
          <div className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
            <h3 id="submit-title" className="text-lg font-extrabold text-[#0f2a44]">
              Submit assessment?</h3>
            <p className="mt-2 text-sm text-[#47617f]">
              You answered {attempt.answered} questions in {fmtClock(elapsed)}.
              After submitting, answers cannot be changed and your skill
              analysis will be generated.</p>
            <div className="mt-5 flex justify-end gap-3">
              <Button variant="ghost" onClick={() => setConfirming(false)}>Not Yet</Button>
              <Button disabled={submit.isPending} onClick={() => submit.mutate()}>
                Submit Assessment</Button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- results -- */
export function ResultsView() {
  const [detailed, setDetailed] = useState(false);
  const q = useQuery({ queryKey: ["phase03-results"],
    queryFn: () => api<{ result: AssessmentResult | null }>("/phase03/assessment/results"),
    retry: 1 });
  const history = useQuery({ queryKey: ["phase03-attempts"],
    queryFn: () => api<{ items: { id: string; status: string;
      score_percent: number | null; skill_level: string | null;
      total_questions: number | null; completed_at: string | null }[] }>(
      "/phase03/assessment/attempts"), retry: 1 });

  if (q.isLoading) return <Spinner label="Loading your results…" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />;
  const r = q.data?.result;
  if (!r) {
    return (
      <SectionCard title="Assessment Results" subtitle="No completed assessment yet">
        <EmptyNote>Take the adaptive skill assessment to see your score,
          skill level and category analysis here.</EmptyNote>
        <Link href="/student/assessment" className={`${primaryLinkCls} mt-4`}>
          <Play className="h-4 w-4" aria-hidden /> Start Assessment</Link>
      </SectionCard>
    );
  }
  const maxPercent = 100;
  return (
    <div className="space-y-6">
      <section className="sb-card p-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-extrabold text-[#0f2a44]">Assessment Results</h2>
            <p className="text-sm text-[#5b7290]">
              Completed {r.completed_at ? new Date(r.completed_at).toLocaleString() : ""} ·
              provisional IRT estimate</p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden /> Completed</span>
        </div>

        <div className="mt-6 grid items-start gap-6 lg:grid-cols-[220px_220px_1fr]">
          <Ring percent={r.score_percent ?? 0} label="Overall Score" size={150} />
          <div className="space-y-3 text-sm">
            <p className="flex items-center gap-2 text-[#47617f]">
              <BarChart3 className="h-5 w-5 text-[#0077e6]" aria-hidden />
              <span>Skill Level<br />
                <strong className="text-lg text-[#0f2a44]">{r.skill_level}</strong></span></p>
            <p className="text-[#47617f]">Total Questions<br />
              <strong className="text-lg text-[#0f2a44]">{r.total_questions}</strong></p>
            <p className="text-[#47617f]">Correct Answers<br />
              <strong className="text-lg text-emerald-600">{r.correct}</strong></p>
            <p className="text-[#47617f]">Incorrect Answers<br />
              <strong className="text-lg text-red-500">{r.incorrect}</strong></p>
          </div>
          <div>
            <h3 className="mb-3 text-sm font-bold text-[#0f2a44]">Category Performance</h3>
            <div className="flex items-end gap-2 overflow-x-auto pb-1" role="img"
              aria-label={r.categories.map((c) => `${c.category} ${c.percent}%`).join(", ")}>
              {r.categories.map((c) => (
                <div key={c.category} className="flex min-w-[52px] flex-1 flex-col items-center gap-1">
                  <span className="text-xs font-bold text-[#0f2a44]">{Math.round(c.percent)}%</span>
                  <div className="flex h-32 w-full items-end rounded-xl bg-[#eff6ff]">
                    <div className="w-full rounded-xl bg-gradient-to-t from-[#0077ff] to-[#00c2ff] transition-all motion-reduce:transition-none"
                      style={{ height: `${Math.max(4, (c.percent / maxPercent) * 100)}%` }} />
                  </div>
                  <span className="text-[11px] font-semibold text-[#5b7290]"
                    title={c.category}>{CATEGORY_SHORT[c.category] ?? c.category}</span>
                </div>
              ))}
            </div>
            <p className="mt-2 text-xs text-[#5b7290]">
              Categories are based on 1–3 questions each in one attempt, so
              treat single-category scores as indicative, not exact.</p>
          </div>
        </div>

        <div className="mt-7 grid gap-4 md:grid-cols-3">
          <div className="rounded-2xl border border-emerald-100 bg-emerald-50/60 p-4">
            <h4 className="mb-2 text-sm font-bold text-emerald-800">Strengths</h4>
            {r.strong.length ? <ul className="space-y-1.5 text-sm text-[#33475f]">
              {r.strong.map((s) => <li key={s} className="flex gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden />{s}</li>)}
            </ul> : <p className="text-sm text-[#5b7290]">No category reached the strong threshold (70%) yet.</p>}
          </div>
          <div className="rounded-2xl border border-[#dce8f7] bg-[#f8fbff] p-4">
            <h4 className="mb-2 text-sm font-bold text-[#062a6e]">Intermediate Areas</h4>
            {r.intermediate.length ? <ul className="space-y-1.5 text-sm text-[#33475f]">
              {r.intermediate.map((s) => <li key={s} className="flex gap-2">
                <BarChart3 className="mt-0.5 h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />{s}</li>)}
            </ul> : <p className="text-sm text-[#5b7290]">None in the intermediate band (40–69%).</p>}
          </div>
          <div className="rounded-2xl border border-amber-100 bg-amber-50/70 p-4">
            <h4 className="mb-2 text-sm font-bold text-amber-800">Areas for Improvement</h4>
            {r.weak.length ? <ul className="space-y-1.5 text-sm text-[#33475f]">
              {r.weak.map((s) => <li key={s} className="flex gap-2">
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden />{s}</li>)}
            </ul> : <p className="text-sm text-[#5b7290]">No weak areas below 40% — well done.</p>}
          </div>
        </div>

        <details className="mt-5 rounded-2xl border border-[#dce8f7] bg-white p-4 text-sm text-[#47617f]">
          <summary className="cursor-pointer font-bold text-[#0f2a44]">
            How your level is calculated</summary>
          <p className="mt-2">{r.level_explanation}</p>
          <p className="mt-1">Your ability estimate (theta) is {r.theta.toFixed(2)} with
            standard error {r.standard_error.toFixed(2)}.</p>
        </details>

        <div className="mt-6 flex flex-wrap gap-3">
          <Button onClick={() => setDetailed((v) => !v)}>
            {detailed ? "Hide Detailed Analysis" : "View Detailed Analysis"}
            <ArrowRight className="ml-1 inline h-4 w-4" aria-hidden /></Button>
          <Link href="/student/preferences" className={primaryLinkCls}>
            <Target className="h-4 w-4" aria-hidden /> Set Learning Goals</Link>
          <Link href="/student/assessment" className={outlineLinkCls}>Retake Assessment</Link>
        </div>
      </section>

      {detailed && (
        <SectionCard title="Detailed Analysis"
          subtitle="Per-category breakdown and your question review">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead><tr className="border-b border-[#dce8f7] text-xs uppercase text-[#5b7290]">
                <th className="py-2 pr-3">Category</th><th className="py-2 pr-3">Asked</th>
                <th className="py-2 pr-3">Correct</th><th className="py-2 pr-3">Score</th>
                <th className="py-2">Classification</th></tr></thead>
              <tbody>
                {r.categories.map((c) => (
                  <tr key={c.category} className="border-b border-[#eef4fc]">
                    <td className="py-2 pr-3 font-semibold text-[#0f2a44]">{c.category}</td>
                    <td className="py-2 pr-3">{c.asked}</td>
                    <td className="py-2 pr-3">{c.correct}</td>
                    <td className="py-2 pr-3">{Math.round(c.percent)}%</td>
                    <td className="py-2 capitalize">{c.classification.toLowerCase()}
                      {c.low_n ? " (few questions)" : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {r.review && (
            <ol className="mt-6 space-y-4">
              {r.review.map((item) => (
                <li key={item.sequence} className="rounded-2xl border border-[#dce8f7] p-4">
                  <p className="text-xs font-bold uppercase tracking-wide text-[#0077e6]">
                    {item.sequence}. {item.category} · {item.difficulty}</p>
                  <p className="mt-1 font-semibold text-[#0f2a44]">{item.prompt}</p>
                  <ul className="mt-2 space-y-1 text-sm">
                    {item.options.map((option, i) => (
                      <li key={option} className={
                        i === item.correct_option_index ? "font-bold text-emerald-700"
                        : i === item.selected_option_index ? "font-semibold text-red-600"
                        : "text-[#47617f]"}>
                        {i === item.correct_option_index ? "✓ " : i === item.selected_option_index ? "✗ " : "· "}
                        {option}{i === item.selected_option_index ? " (your answer)" : ""}
                      </li>
                    ))}
                  </ul>
                  <p className="mt-2 text-sm text-[#47617f]">{item.explanation}</p>
                </li>
              ))}
            </ol>
          )}
        </SectionCard>
      )}

      {(history.data?.items.length ?? 0) > 1 && (
        <SectionCard title="Attempt History" subtitle="Your previous adaptive assessments">
          <ul className="space-y-2 text-sm text-[#47617f]">
            {history.data!.items.map((a) => (
              <li key={a.id} className="flex flex-wrap justify-between gap-2 rounded-xl bg-[#f8fbff] px-4 py-2.5">
                <span>{a.completed_at ? new Date(a.completed_at).toLocaleString() : "In progress"}</span>
                <span className="font-semibold text-[#0f2a44]">
                  {a.status === "COMPLETED"
                    ? `${a.score_percent}% · ${a.skill_level} · ${a.total_questions} questions`
                    : "In progress"}</span>
              </li>
            ))}
          </ul>
        </SectionCard>
      )}
    </div>
  );
}

/* ------------------------------------------------------------ preferences -- */
const PREF_STEPS = ["Goals", "Budget", "Learning Mode", "Availability",
                    "Research", "Confirmation"];

export function PreferencesWizard() {
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["phase03-preferences"],
    queryFn: () => api<Preferences>("/phase03/preferences"), retry: 1 });
  const [form, setForm] = useState<Preferences | null>(null);
  const [step, setStep] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const seeded = useRef(false);

  useEffect(() => {
    if (q.data && !seeded.current) {
      seeded.current = true;
      setForm(q.data);
      setStep(q.data.status === "COMPLETED" ? 6 : q.data.current_step || 1);
    }
  }, [q.data]);

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Preferences>("/phase03/preferences", { method: "PUT", body: JSON.stringify(body) }),
  });
  const complete = useMutation({
    mutationFn: () => api<Preferences>("/phase03/preferences/complete", { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["phase03-journey"] });
      router.push("/student");
    },
    onError: (e) => setError((e as Error).message),
  });

  if (q.isLoading || !form) return <Spinner label="Loading preferences…" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />;

  const set = (patch: Partial<Preferences>) => setForm({ ...form, ...patch });
  const go = async (next: number) => {
    setError(null);
    try {
      const saved = await save.mutateAsync({
        goals: form.goals, custom_goal: form.custom_goal, budget: form.budget,
        learning_mode: form.learning_mode, available_days: form.available_days,
        preferred_start: form.preferred_start, preferred_end: form.preferred_end,
        daily_minutes: form.daily_minutes, weekly_hours: form.weekly_hours,
        research_mode: form.research_mode, research_domains: form.research_domains,
        current_step: next,
      });
      setForm(saved); setStep(next);
    } catch (e) { setError((e as Error).message); }
  };
  const stepValid =
    step === 1 ? form.goals.length > 0 || Boolean(form.custom_goal?.trim())
    : step === 2 ? Boolean(form.budget)
    : step === 3 ? Boolean(form.learning_mode)
    : step === 4 ? form.available_days.length > 0 && Boolean(form.daily_minutes) &&
                   Boolean(form.weekly_hours)
    : step === 5 ? form.research_mode !== null &&
                   (!form.research_mode || form.research_domains.length > 0)
    : true;

  const summary: [string, string][] = [
    ["Goals", [...form.goals, form.custom_goal].filter(Boolean).join(", ") || "—"],
    ["Budget", form.budget ? BUDGET_LABELS[form.budget] : "—"],
    ["Learning Mode", form.learning_mode ? MODE_LABELS[form.learning_mode] : "—"],
    ["Days", form.available_days.join(", ") || "—"],
    ["Daily Time", form.daily_minutes ? `${form.daily_minutes} minutes` : "—"],
    ["Weekly Commitment", form.weekly_hours ? `${form.weekly_hours} hours` : "—"],
    ["Research", form.research_mode === null ? "—" : form.research_mode ? "Yes" : "No"],
  ];

  const radioCard = (active: boolean, label: string, onClick: () => void, sub?: string) => (
    <button key={label} type="button" role="radio" aria-checked={active}
      onClick={onClick}
      className={`flex w-full items-center gap-3 rounded-2xl border px-4 py-3 text-left text-sm font-medium transition motion-reduce:transition-none ${
        active ? "border-[#0077ff] bg-[#e8f4ff] text-[#062a6e]"
        : "border-[#dce8f7] bg-white text-[#33475f] hover:border-[#00c2ff]"}`}>
      <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${
        active ? "border-[#0077ff] bg-[#0077ff] text-white" : "border-[#b9cfe8] text-transparent"}`}>
        <Check className="h-3 w-3" aria-hidden /></span>
      <span>{label}{sub && <span className="block text-xs font-normal text-[#5b7290]">{sub}</span>}</span>
    </button>
  );

  return (
    <WizardShell title="Learning Goals & Preferences"
      subtitle="Help us understand your goals for a better learning journey."
      step={step} total={6} steps={PREF_STEPS} onJump={(n) => void go(n)}
      footer={<>
        {step > 1
          ? <Button variant="ghost" onClick={() => void go(step - 1)}>
              <ArrowLeft className="mr-1 inline h-4 w-4" aria-hidden /> Back</Button>
          : <Link href="/student" className={outlineLinkCls}>Skip for Now</Link>}
        {step < 6
          ? <Button disabled={!stepValid || save.isPending} onClick={() => void go(step + 1)}>
              Next Step <ArrowRight className="ml-1 inline h-4 w-4" aria-hidden /></Button>
          : <Button disabled={complete.isPending}
              onClick={async () => { await go(6); complete.mutate(); }}>
              Complete Setup <ArrowRight className="ml-1 inline h-4 w-4" aria-hidden /></Button>}
      </>}>
      {error && <div className="mb-4"><Notice tone="error">{error}</Notice></div>}
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_300px]">
        <div>
          {step === 1 && (
            <>
              <h3 className="font-bold text-[#0f2a44]">Your Learning Goals</h3>
              <p className="mb-4 text-sm text-[#5b7290]">Select your primary goals (multiple allowed).</p>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {form.options.goals.map((goal) =>
                  radioCard(form.goals.includes(goal), goal,
                    () => set({ goals: toggleIn(form.goals, goal) })))}
              </div>
              <div className="mt-4">
                <Field label="Other (Custom Goal)">
                  <Input value={form.custom_goal ?? ""} placeholder="Describe your own goal"
                    onChange={(e) => set({ custom_goal: e.target.value })} />
                </Field>
              </div>
            </>
          )}
          {step === 2 && (
            <>
              <h3 className="font-bold text-[#0f2a44]">Budget Preferences</h3>
              <p className="mb-4 text-sm text-[#5b7290]">What budget suits your learning?</p>
              <div className="grid gap-2.5 sm:grid-cols-2" role="radiogroup" aria-label="Budget">
                {form.options.budgets.map((b) =>
                  radioCard(form.budget === b, BUDGET_LABELS[b], () => set({ budget: b })))}
              </div>
            </>
          )}
          {step === 3 && (
            <>
              <h3 className="font-bold text-[#0f2a44]">Learning Mode</h3>
              <p className="mb-4 text-sm text-[#5b7290]">How do you prefer to learn?</p>
              <div className="grid gap-2.5 sm:grid-cols-3" role="radiogroup" aria-label="Learning mode">
                {form.options.modes.map((m) =>
                  radioCard(form.learning_mode === m, MODE_LABELS[m],
                    () => set({ learning_mode: m })))}
              </div>
            </>
          )}
          {step === 4 && (
            <>
              <h3 className="font-bold text-[#0f2a44]">Availability</h3>
              <p className="mb-4 text-sm text-[#5b7290]">When can you learn each week?</p>
              <div className="flex flex-wrap gap-2">
                {form.options.weekdays.map((day) => (
                  <ChipToggle key={day} active={form.available_days.includes(day)}
                    onClick={() => set({ available_days: toggleIn(form.available_days, day) })}>
                    {day}</ChipToggle>
                ))}
              </div>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <Field label="Preferred Start Time">
                  <Input type="time" value={form.preferred_start ?? ""}
                    onChange={(e) => set({ preferred_start: e.target.value || null })} />
                </Field>
                <Field label="Preferred End Time">
                  <Input type="time" value={form.preferred_end ?? ""}
                    onChange={(e) => set({ preferred_end: e.target.value || null })} />
                </Field>
                <Field label="Daily Learning Time (minutes)">
                  <Input type="number" min={15} max={720} value={form.daily_minutes ?? ""}
                    onChange={(e) => set({ daily_minutes: e.target.value ? Number(e.target.value) : null })} />
                </Field>
                <Field label="Weekly Commitment (hours)">
                  <Input type="number" min={0.5} max={80} step={0.5} value={form.weekly_hours ?? ""}
                    onChange={(e) => set({ weekly_hours: e.target.value ? Number(e.target.value) : null })} />
                </Field>
              </div>
              {form.daily_minutes && form.available_days.length > 0 && form.weekly_hours &&
                form.weekly_hours > (form.daily_minutes / 60) * form.available_days.length * 1.5 && (
                <p className="mt-3 text-xs text-amber-700">
                  Note: your weekly commitment is much higher than your daily
                  time × available days. You can still save it.</p>
              )}
            </>
          )}
          {step === 5 && (
            <>
              <h3 className="font-bold text-[#0f2a44]">Research Mode</h3>
              <p className="mb-4 text-sm text-[#5b7290]">
                Are you interested in academic research and mentorship?</p>
              <div className="grid gap-2.5 sm:grid-cols-2" role="radiogroup" aria-label="Research mode">
                {radioCard(form.research_mode === true, "Yes, I am interested in research",
                  () => set({ research_mode: true }))}
                {radioCard(form.research_mode === false, "No, not right now",
                  () => set({ research_mode: false, research_domains: [] }))}
              </div>
              {form.research_mode && (
                <div className="mt-5">
                  <p className="mb-2 text-sm font-semibold text-[#0f2a44]">
                    Research interests / domains</p>
                  <div className="flex flex-wrap gap-2">
                    {form.options.research_domains.map((domain) => (
                      <ChipToggle key={domain}
                        active={form.research_domains.includes(domain)}
                        onClick={() => set({ research_domains: toggleIn(form.research_domains, domain) })}>
                        {domain}</ChipToggle>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
          {step === 6 && (
            <>
              <h3 className="font-bold text-[#0f2a44]">Final Confirmation</h3>
              <p className="mb-4 text-sm text-[#5b7290]">
                Review everything before saving. Use Edit to jump back.</p>
              <dl className="space-y-2.5">
                {summary.map(([label, value], i) => (
                  <div key={label} className="flex items-start justify-between gap-3 rounded-2xl border border-[#dce8f7] bg-[#f8fbff] px-4 py-3">
                    <div className="min-w-0">
                      <dt className="text-xs font-bold uppercase tracking-wide text-[#5b7290]">{label}</dt>
                      <dd className="mt-0.5 break-words text-sm font-medium text-[#0f2a44]">{value}</dd>
                    </div>
                    <button type="button" className="shrink-0 text-xs font-bold text-[#0077e6] hover:underline"
                      onClick={() => void go(Math.min(i + 1, 5))}>Edit</button>
                  </div>
                ))}
              </dl>
            </>
          )}
        </div>

        <aside className="relative overflow-hidden rounded-3xl border border-[#dce8f7] bg-gradient-to-br from-[#eff6ff] to-white p-5">
          <Target className="absolute -right-3 -top-3 h-24 w-24 text-[#00c2ff]/20" aria-hidden />
          <h4 className="relative mb-3 text-sm font-bold text-[#0f2a44]">
            Your Preferences Summary</h4>
          <dl className="relative space-y-2.5 text-sm">
            {summary.map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs font-semibold text-[#5b7290]">{label}</dt>
                <dd className="break-words font-medium text-[#0f2a44]">{value}</dd>
              </div>
            ))}
          </dl>
        </aside>
      </div>
    </WizardShell>
  );
}

/* -------------------------------------------------------- dashboard cards -- */
export function useJourney() {
  return useQuery({ queryKey: ["phase03-journey"],
    queryFn: () => api<Journey>("/phase03/journey"), retry: 1 });
}

export function JourneyCards({ name }: { name: string }) {
  const q = useJourney();
  if (q.isLoading) return <Spinner label="Loading your learning journey…" />;
  if (q.isError || !q.data) return null; // dashboard still renders Phase 02 cards
  const j = q.data;
  const latest = j.assessment.latest;
  const goal = j.preferences.goals[0] ?? j.preferences.custom_goal;
  const assessmentPercent = j.assessment.status === "COMPLETED" ? 100
    : j.assessment.status === "IN_PROGRESS"
      ? Math.round((j.assessment.in_progress_answered / 20) * 100) : 0;

  return (
    <div className="space-y-6">
      {j.onboarding.status !== "COMPLETED" && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-[#00c2ff]/50 bg-gradient-to-r from-[#062a6e] to-[#0077e6] p-5 text-white shadow-[0_10px_30px_rgba(0,90,200,0.35)]">
          <div>
            <p className="flex items-center gap-2 font-extrabold">
              <GraduationCap className="h-5 w-5" aria-hidden />
              Complete your onboarding, {name.split(" ")[0]}</p>
            <p className="mt-1 text-sm text-blue-100">
              Tell us about your background and goals so your assessment
              starts at the right level. You are {j.onboarding.percent}% there.</p>
          </div>
          <Link href="/student/onboarding"
            className="rounded-full bg-white px-5 py-2.5 text-sm font-bold text-[#062a6e] transition hover:shadow-[0_0_18px_rgba(255,255,255,0.6)]">
            Complete Onboarding</Link>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <div className="sb-card p-4">
          <p className="mb-2 text-sm font-semibold text-[#5b7290]">Onboarding Status</p>
          <ProgressBar percent={j.onboarding.percent} label="Onboarding" />
          <p className="mt-2 flex items-center gap-1.5 text-xs font-semibold text-[#47617f]">
            {j.onboarding.status === "COMPLETED"
              ? <><CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden /> Completed</>
              : "In progress"}</p>
        </div>
        <div className="sb-card p-4">
          <p className="mb-2 text-sm font-semibold text-[#5b7290]">Assessment Status</p>
          <ProgressBar percent={assessmentPercent} label="Adaptive assessment" />
          <p className="mt-2 flex items-center gap-1.5 text-xs font-semibold text-[#47617f]">
            {j.assessment.status === "COMPLETED"
              ? <><CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden /> Completed</>
              : j.assessment.status === "IN_PROGRESS"
                ? `${j.assessment.in_progress_answered} questions answered — resume anytime`
                : "Not started yet"}</p>
        </div>
        <div className="sb-card flex items-center gap-3 p-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-amber-100 to-amber-50 text-amber-600">
            <Trophy className="h-5 w-5" aria-hidden /></span>
          <div className="min-w-0">
            <p className="text-sm font-medium text-[#5b7290]">Latest Score</p>
            <p className="truncate text-2xl font-extrabold text-[#0f2a44]">
              {latest ? `${Math.round(latest.score_percent ?? 0)}%` : "—"}</p>
            <p className="truncate text-xs text-[#5b7290]">
              {latest ? `Skill Level: ${latest.skill_level} (provisional)` : "Take the assessment to see your score"}</p>
          </div>
        </div>
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#020b2e] to-[#0057c2] p-4 text-white">
          <p className="text-xs font-semibold text-blue-200">Your Learning Goal</p>
          <p className="mt-1 line-clamp-2 font-extrabold">{goal ?? "Not set yet"}</p>
          <Link href="/student/preferences"
            className="mt-3 inline-flex rounded-full bg-[#00a6ff] px-4 py-1.5 text-xs font-bold text-white transition hover:shadow-[0_0_14px_rgba(0,194,255,0.7)]">
            {goal ? "View Details" : "Set Your Goal"}</Link>
        </div>
      </div>

      <div className="grid items-start gap-6 xl:grid-cols-3">
        <SectionCard title="Skill Overview"
          subtitle={latest ? "Category scores from your latest assessment" : "Complete the assessment to see your skills"}
          className="xl:col-span-2">
          {latest && latest.categories.length ? (
            <>
              <div className="flex flex-wrap justify-around gap-4">
                {latest.categories.slice(0, 5).map((c) => (
                  <Ring key={c.category} percent={c.percent} size={92}
                    label={CATEGORY_SHORT[c.category] ?? c.category} sub={c.category} />
                ))}
              </div>
              <div className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
                <p className="rounded-xl bg-emerald-50 px-3.5 py-2.5 text-[#33475f]">
                  <strong className="text-emerald-800">Strong:</strong>{" "}
                  {latest.strong.join(", ") || "—"}</p>
                <p className="rounded-xl bg-amber-50 px-3.5 py-2.5 text-[#33475f]">
                  <strong className="text-amber-800">Improve:</strong>{" "}
                  {latest.weak.join(", ") || "—"}</p>
              </div>
              <p className="mt-3 text-xs text-[#5b7290]">
                Preferred mode: {j.preferences.learning_mode
                  ? MODE_LABELS[j.preferences.learning_mode] : "not set"} ·
                Available: {j.preferences.daily_minutes
                  ? `${j.preferences.daily_minutes} min/day` : "—"}
                {j.preferences.weekly_hours ? `, ${j.preferences.weekly_hours} hrs/week` : ""}</p>
            </>
          ) : (
            <EmptyNote>No assessment results yet. Your category skill rings,
              strengths and improvement areas will appear here.</EmptyNote>
          )}
        </SectionCard>

        <div className="space-y-6">
          <SectionCard title="Quick Actions" subtitle="Your next steps">
            <div className="grid grid-cols-3 gap-2.5 text-center">
              {[
                { href: "/student/assessment/results", label: "View Results", icon: BarChart3 },
                { href: "/student/preferences", label: "Update Preferences", icon: Settings2 },
                { href: "/student/assessment", label: j.assessment.status === "IN_PROGRESS" ? "Resume Assessment" : latest ? "Retake Assessment" : "Start Assessment", icon: Play },
              ].map(({ href, label, icon: Icon }) => (
                <Link key={label} href={href}
                  className="rounded-2xl border border-[#dce8f7] bg-[#f8fbff] px-2 py-3.5 text-xs font-bold text-[#062a6e] transition hover:border-[#00c2ff] hover:shadow-[0_0_12px_rgba(0,194,255,0.3)]">
                  <Icon className="mx-auto mb-1.5 h-6 w-6 text-[#0077e6]" aria-hidden />{label}
                </Link>
              ))}
            </div>
            {j.onboarding.status !== "COMPLETED" && (
              <Link href="/student/onboarding" className={`${outlineLinkCls} mt-3 w-full`}>
                <GraduationCap className="h-4 w-4" aria-hidden /> Complete Onboarding</Link>
            )}
          </SectionCard>
          <SectionCard title="Need Help?" subtitle="Get support from our experts.">
            <Link href="/student/support" className={primaryLinkCls}>
              <HeartHandshake className="h-4 w-4" aria-hidden /> Contact Support</Link>
          </SectionCard>
        </div>
      </div>

      {j.recent_activity.length > 0 && (
        <SectionCard title="Journey Activity" subtitle="Onboarding, assessment and preference events">
          <ul className="space-y-2 text-sm text-[#47617f]">
            {j.recent_activity.map((a, i) => (
              <li key={`${a.title}-${i}`} className="flex items-center gap-2">
                <Award className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
                <span className="font-medium text-[#0f2a44]">{a.title}</span>
                {a.created_at && <span className="text-xs">
                  · {new Date(a.created_at).toLocaleString()}</span>}
              </li>
            ))}
          </ul>
        </SectionCard>
      )}
    </div>
  );
}
