"use client";
import Link from "next/link";
import { use, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Clock, Heart, MapPin, Star } from "lucide-react";
import { api, levelLabel, pkr, type Service, type Teacher } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Avatar, Badge, Button, EmptyState, ErrorState, Field, Input, Spinner, Textarea } from "@/components/ui";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function BookingForm({ teacher, service }: { teacher: Teacher; service: Service | null }) {
  const [when, setWhen] = useState("");
  const [message, setMessage] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isTrial = service === null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null); setDone(null);
    if (!when) { setError("Pick a date and time."); return; }
    const startsAt = new Date(when).toISOString();
    try {
      if (isTrial) {
        await api("/bookings/trials", { method: "POST",
          body: JSON.stringify({ teacher_id: teacher.id, starts_at: startsAt, message }) });
        setDone("Free trial requested. The teacher will confirm or reject it from their dashboard.");
      } else {
        await api("/bookings", { method: "POST",
          body: JSON.stringify({ service_id: service.id, starts_at: startsAt, message }) });
        setDone(`Booking requested for “${service.title}” (${pkr(service.price_pkr)}). Awaiting teacher confirmation.`);
      }
    } catch (err) { setError(err instanceof Error ? err.message : "Request failed"); }
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label={`Date & time (your timezone)${isTrial ? ` — ${teacher.trial_duration_minutes} min free trial` : ""}`}>
        <Input type="datetime-local" required value={when} onChange={(e) => setWhen(e.target.value)} /></Field>
      <Field label="Message to the teacher (optional)">
        <Textarea rows={2} value={message} onChange={(e) => setMessage(e.target.value)} /></Field>
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{error}</p>}
      {done && <p className="rounded-lg bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{done}</p>}
      <Button type="submit" className="w-full">{isTrial ? "Request free trial" : "Request booking"}</Button>
    </form>
  );
}

export default function TeacherDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Service | null | "trial">("trial");
  const [reportReason, setReportReason] = useState("");
  const [reportDone, setReportDone] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);

  const { data: teacher, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["teacher", id],
    queryFn: () => api<Teacher>(`/marketplace/teachers/${id}`),
  });
  const favourite = useMutation({
    mutationFn: () => api(`/marketplace/favourites/${id}`,
      { method: teacher?.is_favourite ? "DELETE" : "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["teacher", id] }),
  });

  if (isLoading) return <div className="mx-auto max-w-5xl px-4 py-10"><Spinner label="Loading teacher…" /></div>;
  if (isError || !teacher) return (
    <div className="mx-auto max-w-5xl px-4 py-10">
      <ErrorState message={(error as Error)?.message ?? "Teacher not found"} onRetry={() => void refetch()} /></div>);

  const canBook = user?.role === "STUDENT";
  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <div className="grid gap-8 lg:grid-cols-[1fr_360px]">
        <div>
          <div className="flex flex-wrap items-start gap-5 rounded-2xl border border-[#DCE8F7] bg-white p-6">
            <Avatar name={teacher.full_name} url={teacher.avatar_url} size={88} />
            <div className="min-w-0 flex-1">
              <h1 className="flex flex-wrap items-center gap-2 text-2xl font-extrabold text-[#0F2A44]">
                {teacher.full_name}
                <span className="inline-flex items-center gap-1 rounded-full bg-[#EFF6FF] px-2.5 py-0.5 text-xs font-bold text-[#0A2540]">
                  <BadgeCheck className="h-4 w-4" aria-hidden /> Verified</span>
              </h1>
              <p className="mt-1 text-[#5B7290]">{teacher.headline}</p>
              <p className="mt-2 flex flex-wrap items-center gap-3 text-sm">
                {teacher.rating_count > 0 && <span className="flex items-center gap-1">
                  <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden />
                  <strong>{teacher.rating_avg.toFixed(1)}</strong> ({teacher.rating_count} reviews)</span>}
                <span>{teacher.experience_years} years experience</span>
                <span className="flex items-center gap-1"><MapPin className="h-4 w-4" aria-hidden />
                  {teacher.city ?? "Pakistan"} · {teacher.teaching_mode.replace("_", " ")}</span>
                <span>{teacher.languages}</span>
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {teacher.subjects.map((s) => <Badge key={s}>{s}</Badge>)}
                {teacher.skills.map((s) => <Badge key={s} tone="grey">{s}</Badge>)}
                {teacher.levels.map((l) => <Badge key={l} tone="amber">{levelLabel(l)}</Badge>)}
              </div>
            </div>
            {canBook && (
              <Button variant="outline" onClick={() => favourite.mutate()} disabled={favourite.isPending}>
                <Heart className={`h-4 w-4 ${teacher.is_favourite ? "fill-[#0B5ED7]" : ""}`} />
                {teacher.is_favourite ? "Favourited" : "Favourite"}</Button>
            )}
          </div>

          <section className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6" aria-labelledby="about-teacher">
            <h2 id="about-teacher" className="text-lg font-bold text-[#0A2540]">About</h2>
            <p className="mt-2 whitespace-pre-line text-[#0F2A44]">{teacher.bio ?? "No biography yet."}</p>
            {teacher.qualifications && <>
              <h3 className="mt-4 font-bold">Qualifications</h3>
              <p className="mt-1 whitespace-pre-line text-[#0F2A44]">{teacher.qualifications}</p></>}
          </section>

          <section className="mt-6" aria-labelledby="listings">
            <h2 id="listings" className="text-lg font-bold text-[#0A2540]">Services &amp; courses</h2>
            {(!teacher.services || teacher.services.length === 0)
              ? <div className="mt-3"><EmptyState title="No approved listings yet"
                  body="This teacher has no public listings right now." /></div>
              : <div className="mt-3 space-y-3">
                  {teacher.services.map((s) => (
                    <article key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-5">
                      <div className="min-w-0">
                        <div className="flex gap-2"><Badge>{s.kind}</Badge>
                          {s.level_code && <Badge tone="grey">{levelLabel(s.level_code)}</Badge>}</div>
                        <h3 className="mt-2 font-bold">{s.title}</h3>
                        <p className="mt-1 text-sm text-[#5B7290]">{s.description}</p>
                        <p className="mt-1 flex items-center gap-1 text-sm text-[#5B7290]">
                          <Clock className="h-4 w-4" aria-hidden /> {s.duration_minutes} minutes · {s.mode.replace("_", " ")}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-xl font-extrabold text-[#0A2540]">{pkr(s.price_pkr)}</p>
                        {s.kind === "COURSE"
                          ? <Link href={`/courses/${s.id}`}
                              className="mt-2 inline-flex rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white">
                              View &amp; enroll</Link>
                          : canBook
                          ? <Button className="mt-2" onClick={() => setSelected(s)}>Book this</Button>
                          : <Link href="/login" className="mt-2 inline-block rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white">Log in to book</Link>}
                      </div>
                    </article>
                  ))}
                </div>}
          </section>

          <section className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6" aria-labelledby="availability">
            <h2 id="availability" className="text-lg font-bold text-[#0A2540]">Weekly availability</h2>
            {(!teacher.availability || teacher.availability.length === 0)
              ? <p className="mt-2 text-sm text-[#5B7290]">No availability published yet.</p>
              : <ul className="mt-2 space-y-1 text-sm">
                  {teacher.availability.map((a) => (
                    <li key={a.id}><strong>{DAYS[a.weekday]}</strong>: {a.start_time.slice(0, 5)}–{a.end_time.slice(0, 5)} ({a.timezone})</li>
                  ))}</ul>}
          </section>

          <section className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6" aria-labelledby="reviews">
            <h2 id="reviews" className="text-lg font-bold text-[#0A2540]">Student reviews</h2>
            {(!teacher.reviews || teacher.reviews.length === 0)
              ? <p className="mt-2 text-sm text-[#5B7290]">No reviews yet.</p>
              : <ul className="mt-3 space-y-3">
                  {teacher.reviews.map((r) => (
                    <li key={r.id} className="border-b border-[#DCE8F7] pb-3 last:border-0">
                      <p className="flex items-center gap-1 text-sm">
                        <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden />
                        <strong>{r.rating}/5</strong>
                        <span className="text-[#5B7290]">{new Date(r.created_at).toLocaleDateString()}</span></p>
                      {r.comment && <p className="mt-1 text-sm">{r.comment}</p>}
                    </li>))}</ul>}
          </section>

          {user && (
            <section className="mt-6 rounded-2xl border border-[#DCE8F7] bg-white p-6" aria-labelledby="report">
              <h2 id="report" className="font-bold">Report this teacher</h2>
              {reportDone
                ? <p className="mt-2 text-sm text-[#0A2540]" role="status">Report submitted for admin review.</p>
                : <form className="mt-3 flex flex-wrap gap-2" onSubmit={async (e) => {
                    e.preventDefault(); setReportError(null);
                    try {
                      await api("/reports", { method: "POST", body: JSON.stringify({
                        target_type: "teacher", target_id: teacher.id, reason: reportReason }) });
                      setReportDone(true);
                    } catch (err) {
                      setReportError(err instanceof Error ? err.message : "Report failed");
                    }
                  }}>
                    <Input required minLength={5} placeholder="Reason for report" value={reportReason}
                      onChange={(e) => setReportReason(e.target.value)} className="min-w-64 flex-1" aria-label="Report reason" />
                    <Button type="submit" variant="outline">Submit report</Button>
                    {reportError && <span className="text-sm text-red-700" role="alert">{reportError}</span>}
                  </form>}
            </section>
          )}
        </div>

        <aside className="h-fit rounded-2xl border border-[#DCE8F7] bg-white p-6 lg:sticky lg:top-24" aria-label="Booking panel">
          <h2 className="text-lg font-bold text-[#0A2540]">
            {selected === "trial" ? "Free trial session"
              : selected ? `Book: ${selected.title}` : "Book a session"}</h2>
          {teacher.trial_available && selected !== "trial" && (
            <button onClick={() => setSelected("trial")} className="mt-1 text-sm font-semibold text-[#0B5ED7] hover:underline">
              ← Or request a free trial instead</button>)}
          <div className="mt-4">
            {canBook
              ? (selected === "trial" && !teacher.trial_available
                  ? <p className="text-sm text-[#5B7290]">This teacher does not offer free trials. Pick a listing to book.</p>
                  : <BookingForm teacher={teacher} service={selected === "trial" ? null : selected} />)
              : <div className="space-y-3 text-sm text-[#5B7290]">
                  <p>{user ? "Only student accounts can request trials and bookings."
                    : "Log in as a student to request a free trial or book a session."}</p>
                  {!user && <Link href="/login" className="inline-block rounded-lg bg-[#0B5ED7] px-4 py-2 font-semibold text-white">Log in</Link>}
                </div>}
          </div>
          <p className="mt-4 border-t border-[#DCE8F7] pt-3 text-xs text-[#5B7290]">
            Students may claim at most 3 free trials with 3 different teachers. Times are checked
            against the teacher&apos;s published availability and existing sessions.</p>
        </aside>
      </div>
    </div>
  );
}
