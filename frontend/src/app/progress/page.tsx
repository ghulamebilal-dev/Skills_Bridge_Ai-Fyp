"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { Card, PageShell } from "@/components/account-form";
import { EmptyState, ErrorState, Spinner } from "@/components/ui";

interface StudentDashboard {
  goals?: { id: string; title: string; status?: string; progress_percent?: number }[];
  enrolled_courses?: { id: string; title: string; progress?: { percent?: number } }[];
  recent_assessments?: { id: string; assessment_title?: string | null; percent?: number | null }[];
  upcoming_classes?: unknown[];
  gamification?: { level?: number; xp?: number; streak_days?: number; progress_percent?: number };
  achievements?: { code: string; name: string }[];
  unread_notifications?: number;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-3xl border border-[#DCE8F7] bg-white p-6 text-center shadow-sm">
      <p className="text-3xl font-extrabold text-[#0A2540]">{value}</p>
      <p className="mt-1 text-sm text-[#5B7290]">{label}</p>
    </div>
  );
}

export default function ProgressPage() {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["student-dashboard"], retry: false,
    queryFn: () => api<StudentDashboard>("/students/me/dashboard"),
  });
  const g = data?.gamification;
  return (
    <RequireRole roles={["STUDENT"]}>
      <PageShell title="Your progress" subtitle="Goals, courses, assessments and XP at a glance.">
        {isLoading && <Spinner label="Loading your progress…" />}
        {isError && <ErrorState message="Could not load your progress. Is the backend running?"
          onRetry={() => void refetch()} />}
        {data && (
          <div className="space-y-6">
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="XP level" value={g?.level != null ? String(g.level) : "—"} />
              <Stat label="Total XP" value={g?.xp != null ? String(g.xp) : "—"} />
              <div className="calm-hide"><Stat label="Day streak" value={g?.streak_days != null ? String(g.streak_days) : "—"} /></div>
              <Stat label="Badges earned" value={String(data.achievements?.length ?? 0)} />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Goals">
                {data.goals?.length ? (
                  <ul className="space-y-3">
                    {data.goals.map((goal) => (
                      <li key={goal.id}>
                        <div className="flex justify-between text-sm">
                          <span className="font-medium text-[#0F2A44]">{goal.title}</span>
                          <span className="text-[#5B7290]">{goal.progress_percent ?? 0}%</span>
                        </div>
                        <div className="mt-1 h-2 rounded-full bg-[#DCE8F7]">
                          <div className="h-2 rounded-full bg-[#2563EB]"
                            style={{ width: `${Math.min(100, goal.progress_percent ?? 0)}%` }} />
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : <EmptyState title="No goals yet" body="Set a learning goal from your dashboard to track it here." />}
              </Card>
              <Card title="Enrolled courses">
                {data.enrolled_courses?.length ? (
                  <ul className="space-y-2 text-sm">
                    {data.enrolled_courses.map((c) => (
                      <li key={c.id} className="flex justify-between gap-3">
                        <Link href={`/courses/${c.id}`} className="font-medium text-[#0B5ED7] hover:underline">{c.title}</Link>
                        <span className="text-[#5B7290]">{c.progress?.percent ?? 0}%</span>
                      </li>
                    ))}
                  </ul>
                ) : <EmptyState title="No enrolled courses yet" body="Browse courses and services to get started." />}
              </Card>
              <Card title="Recent assessments">
                {data.recent_assessments?.length ? (
                  <ul className="space-y-2 text-sm">
                    {data.recent_assessments.map((a) => (
                      <li key={a.id} className="flex justify-between gap-3">
                        <span className="text-[#0F2A44]">{a.assessment_title ?? "Assessment"}</span>
                        <span className="font-semibold text-[#0A2540]">
                          {a.percent != null ? `${Math.round(a.percent)}%` : "—"}</span>
                      </li>
                    ))}
                  </ul>
                ) : <EmptyState title="No assessments yet" body="Take an adaptive assessment to see results here." />}
              </Card>
              <Card title="Keep going">
                <ul className="space-y-2 text-sm">
                  <li><Link href="/learning-path" className="font-semibold text-[#0B5ED7] hover:underline">View your learning path</Link></li>
                  <li><Link href="/adaptive" className="font-semibold text-[#0B5ED7] hover:underline">Take an adaptive assessment</Link></li>
                  <li><Link href="/rewards" className="font-semibold text-[#0B5ED7] hover:underline">XP, badges &amp; rewards</Link></li>
                  <li><Link href="/student" className="font-semibold text-[#0B5ED7] hover:underline">Student dashboard</Link></li>
                </ul>
                {(data.upcoming_classes?.length ?? 0) > 0 && (
                  <p className="mt-3 text-sm text-[#5B7290]">
                    You have {data.upcoming_classes?.length} upcoming class(es).</p>)}
              </Card>
            </div>
          </div>
        )}
      </PageShell>
    </RequireRole>
  );
}
