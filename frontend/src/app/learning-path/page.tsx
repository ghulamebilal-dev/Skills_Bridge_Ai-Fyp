"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Route } from "lucide-react";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { PageShell } from "@/components/account-form";
import { EmptyState, ErrorState, Spinner } from "@/components/ui";

interface LearningPath {
  method?: string;
  steps?: { kind?: string; title: string; reason?: string; link?: string }[];
  recommended_teachers?: {
    teacher_id: string; full_name: string; headline?: string | null;
    rating_avg?: number; subjects?: string[]; reasons?: string[];
  }[];
}

export default function LearningPathPage() {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["learning-path"], retry: false,
    queryFn: () => api<LearningPath>("/students/me/learning-path"),
  });
  return (
    <RequireRole roles={["STUDENT"]}>
      <PageShell title="Your learning path"
        subtitle="Suggested next steps, each with the reason it was chosen for you.">
        {isLoading && <Spinner label="Building your learning path…" />}
        {isError && <ErrorState message="Could not load your learning path. Is the backend running?"
          onRetry={() => void refetch()} />}
        {data && (
          <div className="space-y-8">
            {data.method && (
              <p className="inline-flex items-center gap-2 rounded-full bg-[#EFF6FF] px-3 py-1 text-xs font-semibold text-[#0A2540]">
                <Route className="h-4 w-4 text-[#0B5ED7]" aria-hidden /> Method: {data.method}
              </p>
            )}
            {data.steps?.length ? (
              <ol className="space-y-4">
                {data.steps.map((step, i) => (
                  <li key={`${step.title}-${i}`}
                    className="flex gap-4 rounded-3xl border border-[#DCE8F7] bg-white p-6 shadow-sm">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#0B5ED7] font-bold text-white">
                      {i + 1}</span>
                    <div className="min-w-0">
                      <h2 className="font-bold text-[#0A2540]">{step.title}</h2>
                      {step.reason && <p className="mt-1 text-sm text-[#5B7290]">{step.reason}</p>}
                      {step.link && (
                        <Link href={step.link}
                          className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-[#0B5ED7] hover:underline">
                          Continue <ArrowRight className="h-4 w-4" aria-hidden /></Link>)}
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <EmptyState title="No steps yet"
                body="Complete your profile and take an assessment so recommendations can personalise." />
            )}
            {!!data.recommended_teachers?.length && (
              <section aria-labelledby="recommended-teachers">
                <h2 id="recommended-teachers" className="text-xl font-extrabold text-[#0A2540]">
                  Recommended teachers</h2>
                <div className="mt-4 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                  {data.recommended_teachers.map((t) => (
                    <article key={t.teacher_id}
                      className="rounded-3xl border border-[#DCE8F7] bg-white p-6 shadow-sm">
                      <Link href={`/teachers/${t.teacher_id}`}
                        className="font-bold text-[#0A2540] hover:text-[#0B5ED7]">{t.full_name}</Link>
                      {t.headline && <p className="mt-0.5 text-sm text-[#5B7290]">{t.headline}</p>}
                      {!!t.subjects?.length && (
                        <p className="mt-2 text-sm text-[#0F2A44]">{t.subjects.join(" · ")}</p>)}
                      {!!t.reasons?.length && (
                        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-[#5B7290]">
                          {t.reasons.map((r) => <li key={r}>{r}</li>)}
                        </ul>)}
                    </article>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </PageShell>
    </RequireRole>
  );
}
