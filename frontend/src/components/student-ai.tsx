"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Bot, Star, Target } from "lucide-react";
import { api, levelLabel, pkr } from "@/lib/api";
import {
  breakdownPairs, fmtScalar,
  type CourseRecommendation, type PerformancePrediction,
  type Recommendations, type TeacherRecommendation,
} from "@/lib/ai";
import { AiStatusBadge } from "@/components/ai-shared";
import { Badge, EmptyState, Spinner } from "@/components/ui";

function Reasons({ reasons, breakdown }: {
  reasons?: string[]; breakdown?: TeacherRecommendation["breakdown"];
}) {
  const pairs = breakdownPairs(breakdown);
  return (
    <>
      {(reasons ?? []).length > 0 && (
        <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-sm text-[#5B7290]">
          {(reasons ?? []).map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      {pairs.length > 0 && (
        <p className="mt-1.5 text-xs text-[#5B7290]">
          Score breakdown: {pairs.map(([k, v]) => `${k} ${v}`).join(" · ")}
        </p>
      )}
    </>
  );
}

export function StudentAI() {
  const teachers = useQuery({
    queryKey: ["ai-rec-teachers"],
    queryFn: () => api<Recommendations<TeacherRecommendation>>(
      "/ai/recommendations/teachers?limit=3"),
    retry: 1,
  });
  const courses = useQuery({
    queryKey: ["ai-rec-courses"],
    queryFn: () => api<Recommendations<CourseRecommendation>>(
      "/ai/recommendations/courses?limit=3"),
    retry: 1,
  });
  const prediction = useQuery({
    queryKey: ["ai-performance"],
    queryFn: () => api<PerformancePrediction>("/ai/performance/prediction"),
    retry: 1,
  });

  const pred = prediction.data;
  const predValue = pred ? fmtScalar(pred.prediction) : null;
  const predPairs = pred && !predValue ? breakdownPairs(pred.prediction) : [];
  const featurePairs = pred ? breakdownPairs(pred.features_available) : [];

  return (
    <section className="mt-10" aria-labelledby="student-ai-h">
      <h2 id="student-ai-h" className="flex items-center gap-2 text-lg font-bold text-[#0A2540]">
        <Bot className="h-5 w-5" aria-hidden /> AI for your learning</h2>

      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        <Link href="/student/assistant"
          className="rounded-2xl bg-[#0B5ED7] p-5 font-bold text-white hover:bg-[#0A2540]">
          Open the AI Assistant →
          <span className="mt-1 block text-sm font-normal text-[#EFF6FF]">
            Study plans, teacher matching and answers from your own documents,
            in English or Urdu.</span>
        </Link>
        <Link href="/adaptive"
          className="rounded-2xl border border-[#0B5ED7] bg-white p-5 font-bold text-[#0A2540] hover:bg-[#EFF6FF]">
          <span className="flex items-center gap-2">
            <Target className="h-5 w-5" aria-hidden /> Adaptive assessment →</span>
          <span className="mt-1 block text-sm font-normal text-[#5B7290]">
            Questions that adapt to your answers. Baseline item parameters,
            not calibrated.</span>
        </Link>
      </div>

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <section aria-labelledby="rec-teachers-h">
          <h3 id="rec-teachers-h" className="flex flex-wrap items-center gap-2 font-bold text-[#0A2540]">
            Recommended teachers
            <AiStatusBadge label={teachers.data?.status_label ?? "Baseline Recommendation"} />
          </h3>
          {teachers.data?.method && (
            <p className="mt-0.5 text-xs text-[#5B7290]">Method: {teachers.data.method.replaceAll("_", " ")}</p>)}
          {teachers.isLoading && <Spinner label="Loading teacher recommendations…" />}
          {teachers.isError && (
            <p className="mt-2 text-sm text-red-700" role="alert">
              Recommendations unavailable: {(teachers.error as Error).message}</p>)}
          {teachers.data && (teachers.data.items ?? []).length === 0 && (
            <div className="mt-3"><EmptyState title="No teacher recommendations yet"
              body="Complete your profile and goals so we can match teachers to you." /></div>)}
          <ul className="mt-3 space-y-3">
            {(teachers.data?.items ?? []).map((t) => (
              <li key={t.teacher_id} className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
                <p className="flex flex-wrap items-center gap-2">
                  <Link href={`/teachers/${t.teacher_id}`}
                    className="font-bold text-[#0F2A44] hover:text-[#0B5ED7]">
                    {t.name ?? "Teacher"}</Link>
                  {t.score != null && <Badge>Match score {t.score.toFixed(2)}</Badge>}
                  {t.rating != null && (
                    <span className="flex items-center gap-1 text-sm">
                      <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden />
                      {t.rating.toFixed(1)}</span>)}
                </p>
                <p className="mt-1.5 flex flex-wrap gap-1.5">
                  {(t.subjects ?? []).map((s) => <Badge key={s}>{s}</Badge>)}
                  {(t.levels ?? []).map((l) => (
                    <Badge key={l} tone="grey">{levelLabel(l)}</Badge>))}
                </p>
                <Reasons reasons={t.reasons} breakdown={t.breakdown} />
                {t.price_from_pkr != null && (
                  <p className="mt-1.5 text-sm text-[#5B7290]">From {pkr(t.price_from_pkr)}</p>)}
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="rec-courses-h">
          <h3 id="rec-courses-h" className="flex flex-wrap items-center gap-2 font-bold text-[#0A2540]">
            Recommended courses
            <AiStatusBadge label={courses.data?.status_label ?? "Baseline Recommendation"} />
          </h3>
          {courses.data?.method && (
            <p className="mt-0.5 text-xs text-[#5B7290]">Method: {courses.data.method.replaceAll("_", " ")}</p>)}
          {courses.isLoading && <Spinner label="Loading course recommendations…" />}
          {courses.isError && (
            <p className="mt-2 text-sm text-red-700" role="alert">
              Recommendations unavailable: {(courses.error as Error).message}</p>)}
          {courses.data && (courses.data.items ?? []).length === 0 && (
            <div className="mt-3"><EmptyState title="No course recommendations yet"
              body="Browse the course catalogue while recommendations build up." /></div>)}
          <ul className="mt-3 space-y-3">
            {(courses.data?.items ?? []).map((c) => (
              <li key={c.course_id} className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
                <p className="flex flex-wrap items-center gap-2">
                  <Link href={`/courses/${c.course_id}`}
                    className="font-bold text-[#0F2A44] hover:text-[#0B5ED7]">
                    {c.title ?? "Course"}</Link>
                  {c.score != null && <Badge>Match score {c.score.toFixed(2)}</Badge>}
                </p>
                <p className="mt-1.5 flex flex-wrap gap-1.5">
                  {c.subject && <Badge>{c.subject}</Badge>}
                  {c.level && <Badge tone="grey">{levelLabel(c.level)}</Badge>}
                </p>
                <Reasons reasons={c.reasons} breakdown={c.breakdown} />
                {c.price_pkr != null && (
                  <p className="mt-1.5 text-sm text-[#5B7290]">{pkr(c.price_pkr)}</p>)}
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-5"
        aria-labelledby="perf-h">
        <h3 id="perf-h" className="flex flex-wrap items-center gap-2 font-bold text-[#0A2540]">
          Performance insights
          <AiStatusBadge label={pred?.status_label ?? (pred?.status
            ? pred.status.replaceAll("_", " ").toLowerCase()
                .replace(/^\w/, (c) => c.toUpperCase())
            : undefined)} />
        </h3>
        {prediction.isLoading && <Spinner label="Loading performance insights…" />}
        {prediction.isError && (
          <p className="mt-2 text-sm text-red-700" role="alert">
            Performance insights unavailable: {(prediction.error as Error).message}</p>)}
        {pred && (
          <>
            {pred.detail && <p className="mt-1.5 text-sm text-[#5B7290]">{pred.detail}</p>}
            {predValue && (
              <p className="mt-2 text-sm">Predicted performance: <strong>{predValue}</strong></p>)}
            {predPairs.length > 0 && (
              <ul className="mt-2 space-y-1 text-sm">
                {predPairs.map(([k, v]) => (
                  <li key={k} className="flex justify-between gap-4 rounded-lg bg-[#F5F9FF] px-3 py-2">
                    <span className="capitalize">{k}</span><strong>{v}</strong></li>))}
              </ul>)}
            {!predValue && predPairs.length === 0 && (
              <p className="mt-2 text-sm text-[#5B7290]">
                No prediction is shown because no trained model is available yet.
                We do not display invented forecasts.</p>)}
            {featurePairs.length > 0 && (
              <div className="mt-3">
                <p className="text-sm font-semibold text-[#0A2540]">Your real activity so far</p>
                <ul className="mt-1.5 space-y-1 text-sm">
                  {featurePairs.map(([k, v]) => (
                    <li key={k} className="flex justify-between gap-4 rounded-lg bg-[#F5F9FF] px-3 py-2">
                      <span className="capitalize">{k}</span><strong>{v}</strong></li>))}
                </ul>
              </div>)}
          </>
        )}
      </section>
    </section>
  );
}
