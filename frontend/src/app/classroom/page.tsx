"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole, useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/phase2";
import { Button, EmptyState, ErrorState, Field, Input, Spinner, StatusBadge } from "@/components/ui";

interface ClassroomSession { id: string; title: string; scheduled_start: string;
  status: string; participants: { user_id: string; full_name: string | null;
  attended: boolean }[] }

function Inner() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [when, setWhen] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const sessions = useQuery({ queryKey: ["classroom-sessions"],
    queryFn: () => api<{ items: ClassroomSession[] }>("/classroom/sessions/mine") });
  const create = useMutation({
    mutationFn: () => api("/classroom/sessions", { method: "POST",
      body: JSON.stringify({ title, scheduled_start: new Date(when).toISOString() }) }),
    onSuccess: () => { setMsg("Session scheduled. Invite participants from a booking, "
      + "trial or course, or share the session with enrolled students.");
      void queryClient.invalidateQueries({ queryKey: ["classroom-sessions"] }); },
    onError: (e) => setMsg((e as Error).message),
  });
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Virtual classroom</h1>
      <p className="mt-1 text-sm text-[#5B7290]">
        Real peer-to-peer WebRTC video with server signaling. If no TURN server is
        configured, some strict networks may block media — the session page says so
        plainly instead of faking a call.</p>
      {msg && <p className="mt-3 rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}
      {(user?.role === "TEACHER" || user?.role === "PSYCHOLOGIST") && (
        <form className="mt-6 flex flex-wrap items-end gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-5"
          onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
          <Field label="Session title"><Input required value={title}
            onChange={(e) => setTitle(e.target.value)} placeholder="Live class" /></Field>
          <Field label="Starts at"><Input type="datetime-local" required value={when}
            onChange={(e) => setWhen(e.target.value)} /></Field>
          <Button type="submit" disabled={create.isPending}>Schedule session</Button>
        </form>)}
      <h2 className="mt-10 text-lg font-bold text-[#0A2540]">Your sessions</h2>
      {sessions.isLoading && <Spinner label="Loading sessions…" />}
      {sessions.isError && <div className="mt-4"><ErrorState message={(sessions.error as Error).message} /></div>}
      {sessions.data && sessions.data.items.length === 0 && (
        <div className="mt-4"><EmptyState title="No classroom sessions yet"
          body="Sessions linked to your bookings, trials and courses will appear here." /></div>)}
      <ul className="mt-4 space-y-3">
        {sessions.data?.items.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-4">
            <div>
              <p className="font-bold">{s.title}</p>
              <p className="text-sm text-[#5B7290]">{fmtDate(s.scheduled_start)} ·
                {s.participants.length} participant(s) ·
                {s.participants.filter((p) => p.attended).length} attended</p>
            </div>
            <span className="flex items-center gap-3"><StatusBadge status={s.status} />
              <Link href={`/classroom/${s.id}`}
                className="rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0A2540]">
                Open classroom</Link></span>
          </li>))}
      </ul>
    </div>
  );
}

export default function ClassroomPage() {
  return <RequireRole roles={["STUDENT", "TEACHER", "PSYCHOLOGIST", "ADMIN"]}>
    <Inner /></RequireRole>;
}
