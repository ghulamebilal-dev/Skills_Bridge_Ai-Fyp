"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, pkr } from "@/lib/api";
import { fmtDate, type Course } from "@/lib/phase2";
import { Badge, Button, Field, Input, Spinner, StatusBadge } from "@/components/ui";

interface TeacherDashboard {
  profile_completion_percent: number; verification_status: string;
  rating_avg: number; rating_count: number; courses: Course[];
  upcoming_sessions: { id: string; service_title: string | null; starts_at: string; status: string }[];
  students: { student_id: string; full_name: string;
    course_progress: { course_id: string; progress: { percent: number } }[] }[];
  enrolment_overview: { total_enrollments: number; active: number; completed: number };
  reviews: { rating: number; comment: string | null; created_at: string }[];
  earnings: { sandbox_earned_pkr: number; transactions: number; label: string };
  mentorship_requests: number;
}

export function TeacherPhase2() {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [domains, setDomains] = useState("");
  const dashboard = useQuery({ queryKey: ["teacher-dashboard"],
    queryFn: () => api<TeacherDashboard>("/teachers/me/dashboard") });
  const mentor = useMutation({
    mutationFn: (enabled: boolean) => api("/research/mentors/me", { method: "PUT",
      body: JSON.stringify({ is_research_mentor: enabled,
        research_domains: domains.split(",").map((x) => x.trim()).filter(Boolean) }) }),
    onSuccess: () => { setMsg("Research mentor listing updated.");
      void queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] }); },
    onError: (e) => setMsg((e as Error).message),
  });
  if (dashboard.isLoading) return <Spinner label="Loading teacher overview…" />;
  if (!dashboard.data) return null;
  const d = dashboard.data;
  return (
    <div className="mt-10 space-y-8">
      {msg && <p className="rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}
      <div className="grid gap-4 sm:grid-cols-4">
        <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
          <p className="text-sm text-[#5B7290]">Profile completion</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.profile_completion_percent}%</p>
          <StatusBadge status={d.verification_status} /></div>
        <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
          <p className="text-sm text-[#5B7290]">Rating</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.rating_avg.toFixed(1)}</p>
          <p className="text-xs text-[#5B7290]">{d.rating_count} reviews</p></div>
        <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
          <p className="text-sm text-[#5B7290]">Course enrollments</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.enrolment_overview.total_enrollments}</p>
          <p className="text-xs text-[#5B7290]">{d.enrolment_overview.active} active ·
            {d.enrolment_overview.completed} completed</p></div>
        <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
          <p className="text-sm text-[#5B7290]">Sandbox earnings</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{pkr(d.earnings.sandbox_earned_pkr)}</p>
          <p className="text-xs text-[#5B7290]">{d.earnings.label}</p></div>
      </div>

      <section aria-labelledby="t-courses">
        <h2 id="t-courses" className="text-lg font-bold text-[#0A2540]">My courses</h2>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {d.courses.map((c) => (
            <Link key={c.id} href={`/courses/${c.id}`}
              className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
              <p className="font-bold">{c.title}</p>
              <p className="mt-1 flex items-center gap-2 text-sm text-[#5B7290]">
                <StatusBadge status={c.status} /> {c.lessons_count} lessons ·
                {c.enrolled_count} enrolled · {pkr(c.price_pkr)}</p>
              <p className="mt-1 text-sm font-semibold text-[#0B5ED7]">
                Manage modules, lessons & materials →</p>
            </Link>))}
          {d.courses.length === 0 && (
            <p className="text-sm text-[#5B7290]">Create a course listing above (kind: COURSE),
              then add modules and lessons from its page.</p>)}
        </div>
      </section>

      <div className="grid gap-8 lg:grid-cols-2">
        <section aria-labelledby="t-upcoming">
          <h2 id="t-upcoming" className="text-lg font-bold text-[#0A2540]">Upcoming sessions</h2>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {d.upcoming_sessions.map((s) => (
              <li key={s.id} className="flex justify-between gap-2 p-3 text-sm">
                <span className="font-medium">{s.service_title}</span>
                <span className="text-[#5B7290]">{fmtDate(s.starts_at)} · {s.status}</span></li>))}
            {d.upcoming_sessions.length === 0 && (
              <li className="p-3 text-sm text-[#5B7290]">No upcoming sessions.</li>)}
          </ul>
          <Link href="/classroom" className="mt-3 inline-block text-sm font-semibold text-[#0B5ED7]">
            Open virtual classroom →</Link>
        </section>
        <section aria-labelledby="t-students">
          <h2 id="t-students" className="text-lg font-bold text-[#0A2540]">My students</h2>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {d.students.map((s) => (
              <li key={s.student_id} className="p-3 text-sm">
                <span className="font-medium">{s.full_name}</span>
                {s.course_progress.map((cp) => (
                  <span key={cp.course_id} className="block text-xs text-[#5B7290]">
                    Course progress: {cp.progress.percent}%</span>))}
              </li>))}
            {d.students.length === 0 && (
              <li className="p-3 text-sm text-[#5B7290]">Students appear here after bookings or enrollments.</li>)}
          </ul>
        </section>
      </div>

      <section className="rounded-2xl border border-[#DCE8F7] bg-white p-5" aria-labelledby="mentor-h">
        <h2 id="mentor-h" className="font-bold text-[#0A2540]">Research mentorship listing</h2>
        <p className="mt-1 text-sm text-[#5B7290]">
          Verified teachers can list research mentorship. You have {d.mentorship_requests}
          mentorship request(s). <Link href="/research" className="font-semibold text-[#0B5ED7]">
          Manage mentorships →</Link></p>
        <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault(); mentor.mutate(true);
        }}>
          <Field label="Research domains (comma separated)">
            <Input value={domains} onChange={(e) => setDomains(e.target.value)}
              placeholder="Astrophysics, Research Methods" /></Field>
          <Button type="submit">List as research mentor</Button>
          <Button type="button" variant="outline" onClick={() => mentor.mutate(false)}>
            Remove listing</Button>
        </form>
      </section>

      {d.reviews.length > 0 && (
        <section aria-labelledby="t-reviews">
          <h2 id="t-reviews" className="text-lg font-bold text-[#0A2540]">Recent reviews</h2>
          <ul className="mt-3 space-y-2">
            {d.reviews.map((r, i) => (
              <li key={i} className="rounded-xl border border-[#DCE8F7] bg-white p-3 text-sm">
                <Badge>{r.rating} / 5</Badge> {r.comment ?? ""}
                <span className="block text-xs text-[#5B7290]">{fmtDate(r.created_at)}</span></li>))}
          </ul>
        </section>)}
    </div>
  );
}
