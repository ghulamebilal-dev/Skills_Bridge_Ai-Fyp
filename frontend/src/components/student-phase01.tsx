"use client";
/** Phase 01 student dashboard sections: My Courses, Continue Learning,
 * Achievements, Learning Progress, and Find a Research Mentor.
 * All data is real backend data; empty states are shown honestly. */
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Atom, Award, BookOpen, PlayCircle, Trophy } from "lucide-react";
import { api } from "@/lib/api";
import { EmptyNote, ProgressBar, SectionCard, outlineLinkCls, primaryLinkCls } from "@/components/role-shell";
import { Button, Input, Spinner } from "@/components/ui";

interface Enrolled {
  id: string; title: string;
  progress?: { percent?: number; completed_lessons?: number; total_lessons?: number };
}
interface Researcher {
  id: string; full_name: string; headline?: string; institution?: string;
  research_interests?: string[]; experience_years?: number;
  publication_records?: {
    id: string; title: string; authors?: string | null; venue?: string | null;
    year?: number | null; doi?: string | null; url?: string | null;
  }[];
}

export function StudentPhase01Sections() {
  const queryClient = useQueryClient();
  const [topic, setTopic] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const dashboard = useQuery({
    queryKey: ["student-dashboard"],
    queryFn: () => api<{ enrolled_courses?: Enrolled[];
      gamification?: { level?: number; xp?: number; streak_days?: number } }>(
      "/students/me/dashboard"),
  });
  const gamification = useQuery({
    queryKey: ["gamification-me"],
    queryFn: () => api<{ level?: number; xp?: number; streak_days?: number;
      badges?: { id?: string; code?: string; name?: string; title?: string; earned?: boolean }[] }>("/gamification/me"),
    retry: 1,
  });
  const researchers = useQuery({
    queryKey: ["researchers"],
    queryFn: () => api<{ items: Researcher[] }>("/researchers"),
    retry: 1,
  });
  const requestMentor = useMutation({
    mutationFn: (researcherId: string) => api(
      `/researchers/${researcherId}/mentorship-requests`, {
        method: "POST",
        body: JSON.stringify({ topic: topic.trim() || "Mentorship guidance" }),
      }),
    onSuccess: () => {
      setNotice("Mentorship request sent. The mentor will accept or decline it from their dashboard.");
      void queryClient.invalidateQueries({ queryKey: ["researchers"] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : "Request failed."),
  });

  const enrolled = dashboard.data?.enrolled_courses ?? [];
  const continueCourse = [...enrolled]
    .filter((c) => (c.progress?.percent ?? 0) < 100)
    .sort((a, b) => (b.progress?.percent ?? 0) - (a.progress?.percent ?? 0))[0];
  const xp = gamification.data?.xp ?? dashboard.data?.gamification?.xp;
  const level = gamification.data?.level ?? dashboard.data?.gamification?.level;
  const streak = gamification.data?.streak_days ?? dashboard.data?.gamification?.streak_days;
  const badges = (gamification.data?.badges ?? []).filter((b) => b.earned);
  const percents = enrolled.map((c) => c.progress?.percent)
    .filter((p): p is number => typeof p === "number");
  const overall = percents.length
    ? percents.reduce((a, b) => a + b, 0) / percents.length : null;

  return (
    <>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <SectionCard title="My Courses"
          subtitle="Courses you are enrolled in, with your progress in each."
          action={<Link href="/student/courses" className={outlineLinkCls}>All my learning</Link>}>
          {dashboard.isLoading && <Spinner label="Loading your courses…" />}
          {dashboard.isError && <EmptyNote>Your courses could not be loaded right now.</EmptyNote>}
          {dashboard.data && enrolled.length === 0 && (
            <EmptyNote>
              You are not enrolled in any course yet.{" "}
              <Link href="/courses" className="font-semibold text-[#0077e6] hover:underline">
                Browse courses</Link>{" "}to get started.
            </EmptyNote>
          )}
          <div className="space-y-4">
            {enrolled.slice(0, 5).map((c) => (
              <div key={c.id} className="rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
                <p className="flex items-center gap-2 font-bold text-[#0a2540]">
                  <BookOpen className="h-5 w-5 text-[#0077e6]" aria-hidden /> {c.title}
                </p>
                <div className="mt-3">
                  <ProgressBar percent={c.progress?.percent ?? 0}
                    label={`${c.progress?.completed_lessons ?? 0}/${c.progress?.total_lessons ?? 0} lessons`} />
                </div>
              </div>
            ))}
          </div>
        </SectionCard>

        <div className="space-y-6">
          <SectionCard title="Continue Learning"
            subtitle="Pick up exactly where you left off.">
            {continueCourse ? (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0">
                  <p className="font-bold text-[#0a2540]">{continueCourse.title}</p>
                  <p className="text-sm text-[#47617f]">
                    {Math.round(continueCourse.progress?.percent ?? 0)}% complete ·{" "}
                    {continueCourse.progress?.completed_lessons ?? 0}/
                    {continueCourse.progress?.total_lessons ?? 0} lessons
                  </p>
                </div>
                <Link href={`/student/courses/${continueCourse.id}`} className={primaryLinkCls}>
                  <PlayCircle className="h-4 w-4" aria-hidden /> Continue
                </Link>
              </div>
            ) : (
              <EmptyNote>
                Nothing in progress yet. Enrol in a course or take an assessment
                and your next step will appear here.
              </EmptyNote>
            )}
          </SectionCard>

          <SectionCard title="Learning Progress"
            subtitle="Your overall progress across enrolled courses.">
            {overall != null ? (
              <ProgressBar percent={overall} label="Average course progress" />
            ) : (
              <EmptyNote>Progress appears here once you start a course.</EmptyNote>
            )}
            <p className="mt-3 text-sm text-[#47617f]">
              <Link href="/student/progress" className="font-semibold text-[#0077e6] hover:underline">
                View detailed progress and rewards</Link>
            </p>
          </SectionCard>
        </div>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <SectionCard title="Achievements"
          subtitle="XP, level, streak and badges earned from real learning activity.">
          <div className="grid grid-cols-3 gap-3 text-center">
            {[
              [level != null ? `Level ${level}` : "—", "Current level"],
              [xp != null ? `${xp} XP` : "—", "Experience points"],
              [streak != null ? `${streak} day${streak === 1 ? "" : "s"}` : "—", "Learning streak"],
            ].map(([value, label]) => (
              <div key={label} className="rounded-2xl bg-[#eff6ff] p-4">
                <Trophy className="mx-auto h-5 w-5 text-[#0077e6]" aria-hidden />
                <p className="mt-1 font-extrabold text-[#0a2540]">{value}</p>
                <p className="text-xs text-[#47617f]">{label}</p>
              </div>
            ))}
          </div>
          {badges.length > 0 ? (
            <ul className="mt-4 flex flex-wrap gap-2">
              {badges.map((b, i) => (
                <li key={b.id ?? b.code ?? i}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#eff6ff] px-3 py-1 text-sm font-semibold text-[#062a6e]">
                  <Award className="h-4 w-4 text-[#0077e6]" aria-hidden />
                  {b.name ?? b.title ?? "Badge"}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-sm text-[#47617f]">
              No badges yet — complete lessons and assessments to earn your first one.
            </p>
          )}
        </SectionCard>

        <SectionCard title="Find a Research Mentor"
          subtitle="Verified researchers and mentors you can request guidance from.">
          {notice && (
            <p role="status" className="mb-4 rounded-xl border border-[#c9def7] bg-[#eff6ff] px-4 py-3 text-sm text-[#062a6e]">
              {notice}</p>
          )}
          {researchers.isLoading && <Spinner label="Loading mentors…" />}
          {researchers.data && researchers.data.items.length === 0 && (
            <EmptyNote>No verified researchers are listed yet. Check back soon.</EmptyNote>
          )}
          {(researchers.data?.items ?? []).length > 0 && (
            <>
              <label className="mb-3 block">
                <span className="mb-1 block text-sm font-medium text-[#0a2540]">
                  What do you need guidance on?
                </span>
                <Input value={topic} onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Choosing a final-year research topic" />
              </label>
              <ul className="space-y-3">
                {researchers.data!.items.slice(0, 4).map((r) => (
                  <li key={r.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
                    <div className="min-w-0">
                      <p className="flex items-center gap-2 font-bold text-[#0a2540]">
                        <Atom className="h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
                        {r.full_name}
                      </p>
                      <p className="text-sm text-[#47617f]">
                        {[r.headline, r.institution].filter(Boolean).join(" · ")}
                      </p>
                      {!!r.research_interests?.length && (
                        <p className="mt-1 text-xs text-[#47617f]">
                          {r.research_interests.join(" · ")}
                        </p>
                      )}
                      {!!r.publication_records?.length && (
                        <ul className="mt-2 space-y-1 text-xs text-[#33507a]">
                          {r.publication_records.slice(0, 3).map((pub) => (
                            <li key={pub.id} className="flex items-start gap-1.5">
                              <span aria-hidden>•</span>
                              <span>
                                {pub.url ? (
                                  <a href={pub.url} target="_blank" rel="noopener noreferrer"
                                    className="font-semibold text-[#0077e6] hover:underline">
                                    {pub.title}</a>
                                ) : <span className="font-semibold">{pub.title}</span>}
                                {" "}
                                <span className="text-[#47617f]">
                                  {[pub.authors, pub.venue, pub.year].filter(Boolean).join(" · ")}
                                </span>
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                    <Button type="button" disabled={requestMentor.isPending}
                      onClick={() => requestMentor.mutate(r.id)}>
                      Request mentorship
                    </Button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </SectionCard>
      </div>
    </>
  );
}
