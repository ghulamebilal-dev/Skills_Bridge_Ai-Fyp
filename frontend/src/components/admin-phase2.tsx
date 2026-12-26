"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, pkr } from "@/lib/api";
import { fmtDate } from "@/lib/phase2";
import { Button, Field, Input, Select, Spinner, StatusBadge, Textarea } from "@/components/ui";

interface Overview {
  courses: number; courses_pending_review: number; enrollments: number;
  assessments: number; assessments_published: number; mentorships: number;
  challenges: number; sandbox_transactions: number; sandbox_volume_pkr: number;
  wellbeing: { appointments_total: number; screenings_total: number; privacy_note: string };
}
interface Transaction { id: string; amount_pkr: number; status: string;
  description: string | null; created_at: string }

export function AdminPhase2() {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState({ title: "", body: "", audience_role: "" });
  const overview = useQuery({ queryKey: ["admin-phase2"],
    queryFn: () => api<Overview>("/admin/phase2-overview") });
  const transactions = useQuery({ queryKey: ["admin-transactions"],
    queryFn: () => api<{ items: Transaction[] }>("/admin/transactions") });
  const createAnnouncement = useMutation({
    mutationFn: () => api("/admin/announcements", { method: "POST",
      body: JSON.stringify({ ...announcement,
        audience_role: announcement.audience_role || null }) }),
    onSuccess: () => { setMsg("Announcement sent as in-app notifications.");
      void queryClient.invalidateQueries({ queryKey: ["admin-phase2"] }); },
    onError: (e) => setMsg((e as Error).message),
  });
  if (overview.isLoading) return <Spinner label="Loading Phase 2 overview…" />;
  if (!overview.data) return null;
  const o = overview.data;
  const stats: [string, string][] = [
    ["Courses", `${o.courses} (${o.courses_pending_review} pending review)`],
    ["Enrollments", String(o.enrollments)],
    ["Assessments", `${o.assessments} (${o.assessments_published} published)`],
    ["Mentorships", String(o.mentorships)],
    ["Sandbox transactions", `${o.sandbox_transactions} · ${pkr(o.sandbox_volume_pkr)} volume`],
    ["Wellbeing appointments (count only)", String(o.wellbeing.appointments_total)],
    ["Screenings completed (count only)", String(o.wellbeing.screenings_total)],
  ];
  return (
    <section className="mt-10" aria-labelledby="admin-p2">
      <h2 id="admin-p2" className="text-lg font-bold text-[#0A2540]">
        Learning ecosystem overview</h2>
      {msg && <p className="mt-2 rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}
      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        {stats.map(([label, value]) => (
          <div key={label} className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
            <p className="text-sm text-[#5B7290]">{label}</p>
            <p className="mt-1 font-extrabold text-[#0A2540]">{value}</p></div>))}
      </div>
      <p className="mt-3 text-xs text-[#5B7290]">{o.wellbeing.privacy_note}</p>

      <div className="mt-8 grid gap-8 lg:grid-cols-2">
        <form className="rounded-2xl border border-[#DCE8F7] bg-white p-5"
          onSubmit={(e) => { e.preventDefault(); createAnnouncement.mutate(); }}>
          <h3 className="font-bold text-[#0A2540]">Platform announcement</h3>
          <div className="mt-3 grid gap-3">
            <Field label="Title"><Input required value={announcement.title}
              onChange={(e) => setAnnouncement({ ...announcement, title: e.target.value })} /></Field>
            <Field label="Message"><Textarea required rows={3} value={announcement.body}
              onChange={(e) => setAnnouncement({ ...announcement, body: e.target.value })} /></Field>
            <Field label="Audience">
              <Select value={announcement.audience_role}
                onChange={(e) => setAnnouncement({ ...announcement, audience_role: e.target.value })}>
                <option value="">Everyone</option><option value="STUDENT">Students</option>
                <option value="TEACHER">Teachers</option>
                <option value="PSYCHOLOGIST">Psychologists</option>
              </Select></Field>
            <Button type="submit" disabled={createAnnouncement.isPending}>
              Send announcement</Button>
          </div>
        </form>
        <div>
          <h3 className="font-bold text-[#0A2540]">Recent sandbox transactions</h3>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {transactions.data?.items.slice(0, 10).map((t) => (
              <li key={t.id} className="flex flex-wrap justify-between gap-2 p-3 text-sm">
                <span>{t.description ?? "Sandbox transaction"}
                  <span className="block text-xs text-[#5B7290]">{fmtDate(t.created_at)}</span></span>
                <span className="flex items-center gap-2">
                  <strong>{pkr(t.amount_pkr)}</strong><StatusBadge status={t.status} /></span>
              </li>))}
            {transactions.data && transactions.data.items.length === 0 && (
              <li className="p-3 text-sm text-[#5B7290]">No sandbox transactions yet.</li>)}
          </ul>
        </div>
      </div>
    </section>
  );
}
