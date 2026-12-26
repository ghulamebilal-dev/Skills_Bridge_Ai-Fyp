"use client";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Teacher } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { downloadFile, fmtDate } from "@/lib/phase2";
import { Badge, Button, EmptyState, ErrorState, Field, Input, Spinner, StatusBadge, TeacherCard, Textarea } from "@/components/ui";

interface Mentor extends Teacher { research_domains: string[] }
interface Mentorship { id: string; student_name: string; mentor_name: string;
  research_domain: string; message: string | null; status: string }
interface Session { id: string; starts_at: string; agenda: string | null;
  status: string; progress_note: string | null }
interface Project { id: string; title: string; domain: string | null;
  members: { user_id: string; full_name: string | null }[];
  documents: { id: string; title: string; original_filename: string }[] }

export default function ResearchPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [requestForms, setRequestForms] = useState<Record<string, string>>({});
  const [goalTitle, setGoalTitle] = useState("");
  const [projectTitle, setProjectTitle] = useState("");
  const [memberEmail, setMemberEmail] = useState<Record<string, string>>({});
  const mentors = useQuery({ queryKey: ["mentors", q],
    queryFn: () => api<{ items: Mentor[] }>(`/research/mentors${q ? `?domain=${encodeURIComponent(q)}` : ""}`) });
  const mine = useQuery({ queryKey: ["mentorships", user?.id],
    enabled: !!user && (user.role === "STUDENT" || user.role === "TEACHER"),
    queryFn: () => api<{ items: Mentorship[] }>("/research/mentorships/mine") });
  const goals = useQuery({ queryKey: ["research-goals"], enabled: user?.role === "STUDENT",
    queryFn: () => api<{ items: { id: string; title: string; status: string;
      progress_percent: number }[] }>("/research/goals") });
  const projects = useQuery({ queryKey: ["research-projects"], enabled: !!user,
    queryFn: () => api<{ items: Project[] }>("/research/projects/mine") });
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["mentorships"] });
    void queryClient.invalidateQueries({ queryKey: ["research-goals"] });
    void queryClient.invalidateQueries({ queryKey: ["research-projects"] });
  };
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg(ok); invalidate(); }
    catch (e) { setMsg((e as Error).message); }
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Research mentorship</h1>
      <p className="mt-1 text-sm text-[#5B7290]">
        Connect with verified human research mentors, schedule sessions, track goals
        and share project documents with collaborators.</p>
      {msg && <p className="mt-3 rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}
      <div className="mt-6 max-w-md">
        <Field label="Search by research domain">
          <Input value={q} onChange={(e) => setQ(e.target.value)}
            placeholder="e.g. Astrophysics" /></Field>
      </div>
      {mentors.isLoading && <Spinner label="Loading mentors…" />}
      {mentors.isError && <div className="mt-6"><ErrorState message={(mentors.error as Error).message} /></div>}
      {mentors.data && mentors.data.items.length === 0 && (
        <div className="mt-6"><EmptyState title="No mentors found"
          body="Try another research domain." /></div>)}
      <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {mentors.data?.items.map((m) => (
          <div key={m.id}>
            <TeacherCard teacher={m} />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {m.research_domains.map((d) => <Badge key={d}>{d}</Badge>)}
            </div>
            {user?.role === "STUDENT" && (
              <form className="mt-3 grid gap-2" onSubmit={(e) => {
                e.preventDefault();
                void act(() => api("/research/mentorships", { method: "POST",
                  body: JSON.stringify({ mentor_teacher_id: m.id,
                    research_domain: m.research_domains[0] ?? "Research",
                    message: requestForms[m.id] ?? "" }) }),
                  "Mentorship request sent.");
              }}>
                <Textarea rows={2} placeholder="Tell the mentor about your research"
                  value={requestForms[m.id] ?? ""}
                  onChange={(e) => setRequestForms({ ...requestForms, [m.id]: e.target.value })} />
                <Button type="submit">Request mentorship</Button>
              </form>)}
          </div>))}
      </div>

      {mine.data && mine.data.items.length > 0 && (
        <section className="mt-12" aria-labelledby="my-mentorships">
          <h2 id="my-mentorships" className="text-lg font-bold text-[#0A2540]">My mentorships</h2>
          <div className="mt-3 space-y-4">
            {mine.data.items.map((m) => (
              <MentorshipCard key={m.id} mentorship={m} role={user?.role ?? ""}
                onAct={act} />))}
          </div>
        </section>)}

      {user?.role === "STUDENT" && (
        <section className="mt-12" aria-labelledby="research-goals">
          <h2 id="research-goals" className="text-lg font-bold text-[#0A2540]">Research goals</h2>
          <form className="mt-3 flex max-w-lg gap-2" onSubmit={(e) => {
            e.preventDefault();
            void act(() => api("/research/goals", { method: "POST",
              body: JSON.stringify({ title: goalTitle }) }), "Research goal added.");
            setGoalTitle("");
          }}>
            <Input required value={goalTitle} onChange={(e) => setGoalTitle(e.target.value)}
              placeholder="e.g. Finish literature review" />
            <Button type="submit">Add goal</Button>
          </form>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {goals.data?.items.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
                <span className="font-medium">{g.title}</span>
                <span className="flex items-center gap-2">
                  <StatusBadge status={g.status} /> {g.progress_percent}%
                  <Button variant="outline" onClick={() => void act(() =>
                    api(`/research/goals/${g.id}`, { method: "PATCH",
                      body: JSON.stringify({ progress_percent: Math.min(100, g.progress_percent + 25) }) }),
                    "Progress updated.")}>+25%</Button>
                </span></li>))}
            {goals.data && goals.data.items.length === 0 && (
              <li className="p-4 text-sm text-[#5B7290]">No research goals yet.</li>)}
          </ul>
        </section>)}

      {user && (user.role === "STUDENT" || user.role === "TEACHER") && (
        <section className="mt-12" aria-labelledby="projects-h">
          <h2 id="projects-h" className="text-lg font-bold text-[#0A2540]">Research projects</h2>
          <form className="mt-3 flex max-w-lg gap-2" onSubmit={(e) => {
            e.preventDefault();
            void act(() => api("/research/projects", { method: "POST",
              body: JSON.stringify({ title: projectTitle }) }), "Project created.");
            setProjectTitle("");
          }}>
            <Input required value={projectTitle} onChange={(e) => setProjectTitle(e.target.value)}
              placeholder="Project title" />
            <Button type="submit">Create project</Button>
          </form>
          <div className="mt-4 space-y-4">
            {projects.data?.items.map((p) => (
              <article key={p.id} className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
                <h3 className="font-bold">{p.title}</h3>
                <p className="text-sm text-[#5B7290]">Members: {p.members.map((m) => m.full_name).join(", ")}</p>
                {p.documents.map((d) => (
                  <button key={d.id} className="mt-2 block text-sm font-semibold text-[#0B5ED7] hover:underline"
                    onClick={() => void downloadFile(
                      `/research/projects/${p.id}/documents/${d.id}/download`,
                      d.original_filename).catch((e: Error) => setMsg(e.message))}>
                    Download {d.title} ({d.original_filename})</button>))}
                <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={async (e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  await act(() => api(`/research/projects/${p.id}/documents`,
                    { method: "POST", body: form }), "Document uploaded.");
                }}>
                  <Field label="Document title"><Input name="title" required /></Field>
                  <Field label="File"><Input name="file" type="file" required
                    accept="application/pdf,image/jpeg,image/png,image/webp" /></Field>
                  <Button type="submit" variant="outline">Upload document</Button>
                </form>
                <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => {
                  e.preventDefault();
                  void act(() => api(`/research/projects/${p.id}/members`, { method: "POST",
                    body: JSON.stringify({ email: memberEmail[p.id] ?? "" }) }),
                    "Collaborator added.");
                }}>
                  <Field label="Add collaborator by email">
                    <Input type="email" required value={memberEmail[p.id] ?? ""}
                      onChange={(e) => setMemberEmail({ ...memberEmail, [p.id]: e.target.value })} /></Field>
                  <Button type="submit" variant="outline">Add member</Button>
                </form>
              </article>))}
          </div>
        </section>)}
    </div>
  );
}

function MentorshipCard({ mentorship: m, role, onAct }: {
  mentorship: Mentorship; role: string;
  onAct: (fn: () => Promise<unknown>, ok: string) => Promise<void>;
}) {
  const [when, setWhen] = useState("");
  const sessions = useQuery({ queryKey: ["mentorship-sessions", m.id],
    queryFn: () => api<{ items: Session[] }>(`/research/mentorships/${m.id}/sessions`) });
  const decide = (decision: string) => void onAct(
    () => api(`/research/mentorships/${m.id}/decision`,
      { method: "POST", body: JSON.stringify({ decision }) }),
    `Mentorship ${decision} recorded.`);
  return (
    <article className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-bold">{m.research_domain}</p><StatusBadge status={m.status} />
      </div>
      <p className="mt-1 text-sm text-[#5B7290]">Student: {m.student_name} · Mentor: {m.mentor_name}</p>
      {m.message && <p className="mt-1 text-sm">{m.message}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {role === "TEACHER" && m.status === "PENDING" && <>
          <Button onClick={() => decide("confirm")}>Accept</Button>
          <Button variant="danger" onClick={() => decide("reject")}>Reject</Button></>}
        {(m.status === "PENDING" || m.status === "CONFIRMED") && (
          <Button variant="outline" onClick={() => decide("cancel")}>Cancel</Button>)}
        {role === "TEACHER" && m.status === "CONFIRMED" && (
          <Button variant="outline" onClick={() => decide("complete")}>Mark complete</Button>)}
      </div>
      {m.status === "CONFIRMED" && (
        <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault();
          void onAct(() => api(`/research/mentorships/${m.id}/sessions`, { method: "POST",
            body: JSON.stringify({ starts_at: new Date(when).toISOString(),
              agenda: "Mentorship session" }) }), "Session scheduled.");
        }}>
          <Field label="Schedule session"><Input type="datetime-local" required value={when}
            onChange={(e) => setWhen(e.target.value)} /></Field>
          <Button type="submit" variant="outline">Schedule</Button>
        </form>)}
      <ul className="mt-3 space-y-2 text-sm">
        {sessions.data?.items.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F5F9FF] p-3">
            <span>{fmtDate(s.starts_at)} · {s.status}
              {s.progress_note ? ` · ${s.progress_note}` : ""}</span>
            {s.status !== "COMPLETED" && (
              <Button variant="outline" onClick={() => void onAct(() =>
                api(`/research/mentorships/${m.id}/sessions/${s.id}/complete`,
                  { method: "POST", body: JSON.stringify({ progress_note: "Session held" }) }),
                "Session completed.")}>Complete session</Button>)}
          </li>))}
      </ul>
    </article>
  );
}
