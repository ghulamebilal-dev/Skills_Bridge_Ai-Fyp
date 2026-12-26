"use client";
import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, LEVELS, pkr } from "@/lib/api";
import { fmtDate, type Course } from "@/lib/phase2";
import { Badge, Button, Field, Input, Select, Spinner, StatusBadge } from "@/components/ui";

interface Dashboard {
  profile: { academic_level: string | null; subjects_interests: string[];
    preferred_language: string; budget_max_pkr: number | null;
    leaderboard_opt_in: boolean; calm_mode: boolean };
  goals: { id: string; title: string; status: string; progress_percent: number }[];
  enrolled_courses: Course[];
  upcoming_classes: { id: string; service_title: string | null; starts_at: string; status: string }[];
  recent_assessments: { id: string; assessment_title: string | null; percent: number | null }[];
  gamification: { level: number; xp: number; streak_days: number };
  achievements: { code: string; name: string }[];
  unread_notifications: number;
  recommended_teachers: { teacher_id: string; full_name: string; reasons: string[] }[];
}
interface Transaction { id: string; amount_pkr: number; refunded_pkr: number;
  status: string; description: string | null; created_at: string }

export function StudentPhase2() {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [goalTitle, setGoalTitle] = useState("");
  const [prefs, setPrefs] = useState<Record<string, string>>({});
  const dashboard = useQuery({ queryKey: ["student-dashboard"],
    queryFn: () => api<Dashboard>("/students/me/dashboard") });
  const path = useQuery({ queryKey: ["learning-path"],
    queryFn: () => api<{ method: string; steps: { kind: string; title: string;
      reason: string; link: string }[] }>("/students/me/learning-path") });
  const adaptive = useQuery({ queryKey: ["adaptive"],
    queryFn: () => api<{ method: string;
      knowledge_gaps: { topic: string; accuracy_percent: number; status: string }[];
      estimated_progress_percent: number | null }>("/students/me/adaptive") });
  const payments = useQuery({ queryKey: ["payments-mine"],
    queryFn: () => api<{ items: Transaction[] }>("/payments/mine") });
  const announcements = useQuery({ queryKey: ["announcements"],
    queryFn: () => api<{ items: { id: string; title: string; body: string }[] }>("/announcements") });
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
    void queryClient.invalidateQueries({ queryKey: ["learning-path"] });
    void queryClient.invalidateQueries({ queryKey: ["payments-mine"] });
  };
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg(ok); invalidate(); }
    catch (e) { setMsg((e as Error).message); }
  };

  if (dashboard.isLoading) return <Spinner label="Loading your learning dashboard…" />;
  if (!dashboard.data) return null;
  const d = dashboard.data;
  const pref = (k: string, fb: string) => prefs[k] ?? fb;

  return (
    <div className="mt-10 space-y-10">
      {msg && <p className="rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}
      <div className="grid gap-4 sm:grid-cols-4">
        <Link href="/student/progress" className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
          <p className="text-sm text-[#5B7290]">Level {d.gamification.level}</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.gamification.xp} XP</p>
          <p className="calm-hide text-xs text-[#5B7290]">{d.gamification.streak_days}-day streak</p></Link>
        <Link href="/courses" className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
          <p className="text-sm text-[#5B7290]">Enrolled courses</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.enrolled_courses.length}</p></Link>
        <Link href="/assessments" className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
          <p className="text-sm text-[#5B7290]">Recent assessments</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.recent_assessments.length}</p></Link>
        <Link href="/notifications" className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
          <p className="text-sm text-[#5B7290]">Unread notifications</p>
          <p className="text-2xl font-extrabold text-[#0A2540]">{d.unread_notifications}</p></Link>
      </div>

      {announcements.data && announcements.data.items.length > 0 && (
        <section aria-labelledby="ann-h">
          <h2 id="ann-h" className="text-lg font-bold text-[#0A2540]">Announcements</h2>
          {announcements.data.items.slice(0, 3).map((a) => (
            <div key={a.id} className="mt-2 rounded-xl bg-[#EFF6FF] p-3 text-sm">
              <strong>{a.title}</strong> — {a.body}</div>))}
        </section>)}

      <section aria-labelledby="path-h">
        <h2 id="path-h" className="text-lg font-bold text-[#0A2540]">Your learning path</h2>
        <p className="text-xs text-[#5B7290]">Method: {path.data?.method}. Every step explains why.</p>
        <div className="mt-3 space-y-3">
          {path.data?.steps.map((s, i) => (
            <Link key={i} href={s.link}
              className="block rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
              <p className="font-bold">{s.title}</p>
              <p className="mt-1 text-sm text-[#5B7290]">{s.reason}</p></Link>))}
        </div>
        {adaptive.data && adaptive.data.knowledge_gaps.length > 0 && (
          <p className="mt-3 text-sm">Knowledge gaps: {adaptive.data.knowledge_gaps
            .map((g) => `${g.topic} (${g.accuracy_percent}%, ${g.status})`).join(" · ")}</p>)}
      </section>

      <section aria-labelledby="my-courses-h">
        <h2 id="my-courses-h" className="text-lg font-bold text-[#0A2540]">My courses</h2>
        {d.enrolled_courses.length === 0 && (
          <p className="mt-2 text-sm text-[#5B7290]">No enrollments yet — <Link className="font-semibold text-[#0B5ED7]" href="/courses">browse courses</Link>.</p>)}
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {d.enrolled_courses.map((c) => (
            <Link key={c.id} href={`/courses/${c.id}`}
              className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
              <p className="font-bold">{c.title}</p>
              <p className="text-sm text-[#5B7290]">{c.progress?.percent ?? 0}% complete ·
                {c.progress?.completed_lessons ?? 0}/{c.progress?.total_lessons ?? 0} lessons</p>
              <div className="mt-2 h-2 rounded-full bg-[#EFF6FF]">
                <div className="h-2 rounded-full bg-[#0B5ED7]"
                  style={{ width: `${c.progress?.percent ?? 0}%` }} /></div>
            </Link>))}
        </div>
      </section>

      <div className="grid gap-8 lg:grid-cols-2">
        <section aria-labelledby="goals-h">
          <h2 id="goals-h" className="text-lg font-bold text-[#0A2540]">Learning goals</h2>
          <form className="mt-3 flex gap-2" onSubmit={(e) => {
            e.preventDefault();
            void act(() => api("/students/me/goals", { method: "POST",
              body: JSON.stringify({ title: goalTitle }) }), "Goal added.");
            setGoalTitle("");
          }}>
            <Input required value={goalTitle} onChange={(e) => setGoalTitle(e.target.value)}
              placeholder="New learning goal" />
            <Button type="submit">Add</Button>
          </form>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {d.goals.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
                <span className="font-medium">{g.title}</span>
                <span className="flex items-center gap-2"><StatusBadge status={g.status} />
                  {g.progress_percent}%
                  {g.status === "ACTIVE" && (
                    <Button variant="outline" onClick={() => void act(() =>
                      api(`/students/me/goals/${g.id}`, { method: "PATCH",
                        body: JSON.stringify({ progress_percent: Math.min(100, g.progress_percent + 25) }) }),
                      "Goal progress updated.")}>+25%</Button>)}
                </span></li>))}
            {d.goals.length === 0 && <li className="p-3 text-sm text-[#5B7290]">No goals yet.</li>}
          </ul>
          {d.achievements.length > 0 && (
            <p className="mt-3 flex flex-wrap gap-1.5">
              {d.achievements.map((a) => <Badge key={a.code}>{a.name}</Badge>)}</p>)}
        </section>

        <section aria-labelledby="prefs-h" className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
          <h2 id="prefs-h" className="font-bold text-[#0A2540]">Learning preferences</h2>
          <form className="mt-3 grid gap-3" onSubmit={(e) => {
            e.preventDefault();
            void act(() => api("/students/me/preferences", { method: "PUT",
              body: JSON.stringify({
                academic_level: pref("level", d.profile.academic_level ?? "") || null,
                subjects_interests: pref("interests", d.profile.subjects_interests.join(", "))
                  .split(",").map((x) => x.trim()).filter(Boolean),
                preferred_language: pref("language", d.profile.preferred_language),
                budget_max_pkr: pref("budget", String(d.profile.budget_max_pkr ?? ""))
                  ? Number(pref("budget", String(d.profile.budget_max_pkr ?? ""))) : null,
                leaderboard_opt_in: pref("leaderboard", String(d.profile.leaderboard_opt_in)) === "true",
                calm_mode: pref("calm", String(d.profile.calm_mode)) === "true",
              }) }), "Preferences saved. Recommendations updated.");
          }}>
            <Field label="Preferred academic level">
              <Select value={pref("level", d.profile.academic_level ?? "")}
                onChange={(e) => setPrefs({ ...prefs, level: e.target.value })}>
                <option value="">Select level</option>
                {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
              </Select></Field>
            <Field label="Subjects of interest (comma separated)">
              <Input value={pref("interests", d.profile.subjects_interests.join(", "))}
                onChange={(e) => setPrefs({ ...prefs, interests: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Preferred language">
                <Input value={pref("language", d.profile.preferred_language)}
                  onChange={(e) => setPrefs({ ...prefs, language: e.target.value })} /></Field>
              <Field label="Budget max (PKR)">
                <Input type="number" min={0} value={pref("budget", String(d.profile.budget_max_pkr ?? ""))}
                  onChange={(e) => setPrefs({ ...prefs, budget: e.target.value })} /></Field>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox"
                checked={pref("leaderboard", String(d.profile.leaderboard_opt_in)) === "true"}
                onChange={(e) => setPrefs({ ...prefs, leaderboard: String(e.target.checked) })} />
              Show me on the opt-in leaderboard</label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox"
                checked={pref("calm", String(d.profile.calm_mode)) === "true"}
                onChange={(e) => setPrefs({ ...prefs, calm: String(e.target.checked) })} />
              Calm mode (hide leaderboard and competitive prompts)</label>
            <Button type="submit">Save preferences</Button>
          </form>
        </section>
      </div>

      <section aria-labelledby="rec-h">
        <h2 id="rec-h" className="text-lg font-bold text-[#0A2540]">Recommended teachers</h2>
        <p className="text-xs text-[#5B7290]">Transparent baseline rules, not machine learning.</p>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {d.recommended_teachers.map((t) => (
            <Link key={t.teacher_id} href={`/teachers/${t.teacher_id}`}
              className="rounded-2xl border border-[#DCE8F7] bg-white p-4 hover:shadow">
              <p className="font-bold">{t.full_name}</p>
              <ul className="mt-1 list-disc pl-5 text-sm text-[#5B7290]">
                {t.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </Link>))}
        </div>
      </section>

      <section aria-labelledby="pay-h">
        <h2 id="pay-h" className="text-lg font-bold text-[#0A2540]">Sandbox payments</h2>
        <p className="text-xs text-[#5B7290]">Simulated transactions only — no real money, no card data.</p>
        <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
          {payments.data?.items.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
              <span>{t.description ?? "Sandbox transaction"}
                <span className="block text-xs text-[#5B7290]">{fmtDate(t.created_at)}</span></span>
              <span className="flex items-center gap-2">
                <strong>{pkr(t.amount_pkr)}</strong><StatusBadge status={t.status} />
                {t.status === "PENDING" && (
                  <Button variant="outline" onClick={() => void act(() =>
                    api(`/payments/${t.id}/sandbox-pay`, { method: "POST",
                      body: JSON.stringify({ outcome: "success" }) }),
                    "Sandbox payment simulated.")}>Simulate pay</Button>)}
                {(t.status === "SUCCEEDED" || t.status === "PARTIALLY_REFUNDED") && (
                  <Button variant="outline" onClick={() => void act(() =>
                    api(`/payments/${t.id}/refund`, { method: "POST", body: "{}" }),
                    "Sandbox refund simulated.")}>Simulate refund</Button>)}
              </span></li>))}
          {payments.data && payments.data.items.length === 0 && (
            <li className="p-3 text-sm text-[#5B7290]">No sandbox transactions yet.</li>)}
        </ul>
      </section>
    </div>
  );
}
