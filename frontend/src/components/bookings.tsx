"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, pkr } from "@/lib/api";
import { Button, EmptyState, ErrorState, Spinner, StatusBadge } from "./ui";

export interface BookingItem {
  id: string; teacher_name?: string; service_title?: string; starts_at: string;
  ends_at: string; status: string; price_pkr: number; message?: string;
}
export interface TrialItem {
  id: string; teacher_name?: string; student_name?: string; starts_at: string;
  ends_at: string; status: string; message?: string;
}
export interface MyBookings {
  bookings: BookingItem[]; trials: TrialItem[];
  trial_teachers_used: number; trial_teachers_limit: number;
}

export function useMyBookings() {
  return useQuery({ queryKey: ["my-bookings"], queryFn: () => api<MyBookings>("/bookings/mine") });
}

function ReviewForm({ bookingId }: { bookingId: string }) {
  const queryClient = useQueryClient();
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (done) return <p className="text-sm text-[#0A2540]" role="status">Thanks for your review.</p>;
  return (
    <form className="mt-2 flex flex-wrap items-center gap-2" onSubmit={async (e) => {
      e.preventDefault(); setError(null);
      try {
        await api(`/bookings/${bookingId}/review`, { method: "POST",
          body: JSON.stringify({ rating, comment }) });
        setDone(true);
        void queryClient.invalidateQueries({ queryKey: ["my-bookings"] });
      } catch (err) { setError(err instanceof Error ? err.message : "Review failed"); }
    }}>
      <label className="text-sm">Rating
        <select value={rating} onChange={(e) => setRating(Number(e.target.value))}
          className="ml-2 rounded-lg border border-[#DCE8F7] px-2 py-1">
          {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} stars</option>)}
        </select></label>
      <input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Comment (optional)"
        className="min-w-48 flex-1 rounded-lg border border-[#DCE8F7] px-3 py-1.5 text-sm" aria-label="Review comment" />
      <Button type="submit" variant="outline">Submit review</Button>
      {error && <span className="text-sm text-red-700" role="alert">{error}</span>}
    </form>
  );
}

export function BookingLists({ role }: { role: "STUDENT" | "TEACHER" }) {
  const queryClient = useQueryClient();
  const { data, isLoading, isError, error, refetch } = useMyBookings();
  const decide = useMutation({
    mutationFn: ({ kind, id, decision }: { kind: string; id: string; decision: string }) =>
      api(kind === "trial" ? `/bookings/trials/${id}/decision` : `/bookings/${id}/decision`,
        { method: "POST", body: JSON.stringify({ decision }) }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["my-bookings"] }),
  });

  if (isLoading) return <Spinner label="Loading bookings…" />;
  if (isError || !data) return <ErrorState message={(error as Error)?.message ?? "Failed"}
    onRetry={() => void refetch()} />;

  const actions = (kind: string, id: string, status: string) => (
    <div className="flex flex-wrap gap-2">
      {role === "TEACHER" && status === "PENDING" && <>
        <Button onClick={() => decide.mutate({ kind, id, decision: "confirm" })}>Confirm</Button>
        <Button variant="danger" onClick={() => decide.mutate({ kind, id, decision: "reject" })}>Reject</Button></>}
      {role === "TEACHER" && status === "CONFIRMED" &&
        <Button onClick={() => decide.mutate({ kind, id, decision: "complete" })}>Mark completed</Button>}
      {["PENDING", "CONFIRMED"].includes(status) &&
        <Button variant="outline" onClick={() => decide.mutate({ kind, id, decision: "cancel" })}>Cancel</Button>}
    </div>
  );
  const when = (iso: string) => new Date(iso).toLocaleString(undefined,
    { dateStyle: "medium", timeStyle: "short" });

  return (
    <div className="space-y-8">
      {role === "STUDENT" && (
        <p className="rounded-xl bg-[#EFF6FF] p-4 text-sm font-medium text-[#0A2540]">
          Free trials used: {data.trial_teachers_used} of {data.trial_teachers_limit} different
          teachers. Rejected or cancelled trials do not count.</p>)}
      <section aria-labelledby="trials-h">
        <h2 id="trials-h" className="text-lg font-bold text-[#0A2540]">Free trial requests</h2>
        {data.trials.length === 0
          ? <div className="mt-3"><EmptyState title="No trial requests yet"
              body={role === "STUDENT" ? "Browse the marketplace and request a free trial." : "Student trial requests will appear here."} /></div>
          : <ul className="mt-3 space-y-3">{data.trials.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-4">
                <div>
                  <p className="font-semibold">{role === "STUDENT" ? t.teacher_name : t.student_name}</p>
                  <p className="text-sm text-[#5B7290]">{when(t.starts_at)} – {when(t.ends_at)}</p>
                  {t.message && <p className="mt-1 text-sm">“{t.message}”</p>}
                </div>
                <div className="flex items-center gap-3"><StatusBadge status={t.status} />
                  {actions("trial", t.id, t.status)}</div>
              </li>))}</ul>}
      </section>
      <section aria-labelledby="bookings-h">
        <h2 id="bookings-h" className="text-lg font-bold text-[#0A2540]">Bookings</h2>
        {data.bookings.length === 0
          ? <div className="mt-3"><EmptyState title="No bookings yet"
              body={role === "STUDENT" ? "Book a service from a teacher profile." : "Paid bookings will appear here."} /></div>
          : <ul className="mt-3 space-y-3">{data.bookings.map((b) => (
              <li key={b.id} className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold">{b.service_title}</p>
                    <p className="text-sm text-[#5B7290]">{b.teacher_name} · {when(b.starts_at)} · {pkr(b.price_pkr)}</p>
                    {b.message && <p className="mt-1 text-sm">“{b.message}”</p>}
                  </div>
                  <div className="flex items-center gap-3"><StatusBadge status={b.status} />
                    {actions("booking", b.id, b.status)}</div>
                </div>
                {role === "STUDENT" && b.status === "COMPLETED" && <ReviewForm bookingId={b.id} />}
              </li>))}</ul>}
      </section>
      {decide.isError && <ErrorState message={(decide.error as Error).message} />}
    </div>
  );
}
