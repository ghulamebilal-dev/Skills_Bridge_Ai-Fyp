"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, pkr } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/phase2";
import { Badge, Button, EmptyState, ErrorState, Field, Input, Spinner, StatusBadge, Textarea } from "@/components/ui";
import { ConsentBlock } from "@/components/blueprint";
import Link from "next/link";

interface Psychologist { id: string; full_name: string; specialization: string | null;
  bio: string | null; experience_years: number; languages: string;
  session_fee_pkr: number; verification_status: string;
  availability: { id: string; weekday: number }[] }
interface Instrument { code: string; name: string; intro: string; options: string[];
  questions: string[]; note: string }
interface ScreeningResult { id: string; instrument: string; total_score: number;
  score_band: string; interpretation: string; created_at: string;
  safety_guidance?: { message: string; steps: string[]; crisis_contacts: string; note: string } }
interface Appointment { id: string; psychologist_name: string; student_name: string;
  starts_at: string; status: string; reason: string | null }

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function WellbeingPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [when, setWhen] = useState<Record<string, string>>({});
  const [reason, setReason] = useState<Record<string, string>>({});
  const [instrumentCode, setInstrumentCode] = useState("PHQ9");
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [consent, setConsent] = useState(false);
  const [guardianConsent, setGuardianConsent] = useState(false);
  const [result, setResult] = useState<ScreeningResult | null>(null);
  const psychologists = useQuery({ queryKey: ["psychologists"],
    queryFn: () => api<{ items: Psychologist[] }>("/wellbeing/psychologists") });
  const instruments = useQuery({ queryKey: ["instruments"],
    queryFn: () => api<{ instruments: Instrument[]; crisis_contacts: string }>(
      "/wellbeing/screening/instruments") });
  const mine = useQuery({ queryKey: ["wellbeing-appointments", user?.id],
    enabled: user?.role === "STUDENT",
    queryFn: () => api<{ items: Appointment[] }>("/wellbeing/appointments/mine") });
  const myScreenings = useQuery({ queryKey: ["my-screenings"],
    enabled: user?.role === "STUDENT",
    queryFn: () => api<{ items: (ScreeningResult & { answers: number[] })[]; note: string }>(
      "/wellbeing/screening/mine") });
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["wellbeing-appointments"] });
    void queryClient.invalidateQueries({ queryKey: ["my-screenings"] });
  };
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg(ok); invalidate(); }
    catch (e) { setMsg((e as Error).message); }
  };
  const submitScreening = useMutation({
    mutationFn: () => api<ScreeningResult>("/wellbeing/screening", { method: "POST",
      body: JSON.stringify({ instrument: instrumentCode, consent,
        answers: instrument!.questions.map((_, i) => answers[i] ?? -1) }) }),
    onSuccess: (data) => { setResult(data); setMsg(null); invalidate(); },
    onError: (e) => setMsg((e as Error).message),
  });
  const instrument = instruments.data?.instruments.find((i) => i.code === instrumentCode);

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Student wellbeing</h1>
      <p className="mt-1 max-w-3xl text-sm text-[#5B7290]">
        Private, consent-based support from verified psychologists. Teachers never see
        your wellbeing information, and screening never diagnoses anything.</p>
      {instruments.data && (
        <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900" role="note">
          If you are in crisis right now: {instruments.data.crisis_contacts}.</p>)}
      {msg && <p className="mt-3 rounded-xl bg-[#EFF6FF] p-3 text-sm font-medium text-[#0A2540]" role="status">{msg}</p>}

      <h2 className="mt-10 text-lg font-bold text-[#0A2540]">Verified psychologists</h2>
      {psychologists.isLoading && <Spinner label="Loading psychologists…" />}
      {psychologists.isError && <ErrorState message={(psychologists.error as Error).message} />}
      {psychologists.data && psychologists.data.items.length === 0 && (
        <div className="mt-3"><EmptyState title="No verified psychologists yet"
          body="Profiles appear here after admin verification." /></div>)}
      <div className="mt-4 grid gap-5 sm:grid-cols-2">
        {psychologists.data?.items.map((p) => (
          <article key={p.id} className="rounded-2xl border border-[#DCE8F7] bg-white p-5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-bold">{p.full_name}</h3><StatusBadge status={p.verification_status} />
            </div>
            <p className="mt-1 text-sm text-[#5B7290]">{p.specialization} · {p.experience_years} yrs ·
              {p.languages} · {pkr(p.session_fee_pkr)} / session</p>
            {p.bio && <p className="mt-2 text-sm">{p.bio}</p>}
            <p className="mt-2 text-xs text-[#5B7290]">Available: {
              [...new Set(p.availability.map((a) => DAYS[a.weekday]))].join(", ") || "on request"}</p>
            {user?.role === "STUDENT" && (
              <form className="mt-4 grid gap-2" onSubmit={(e) => {
                e.preventDefault();
                void act(() => api("/wellbeing/appointments", { method: "POST",
                  body: JSON.stringify({ psychologist_id: p.id,
                    starts_at: new Date(when[p.id]).toISOString(),
                    reason: reason[p.id] ?? "" }) }), "Appointment requested.");
              }}>
                <Field label="Preferred time"><Input type="datetime-local" required
                  value={when[p.id] ?? ""}
                  onChange={(e) => setWhen({ ...when, [p.id]: e.target.value })} /></Field>
                <Field label="What would you like support with? (private)">
                  <Textarea rows={2} value={reason[p.id] ?? ""}
                    onChange={(e) => setReason({ ...reason, [p.id]: e.target.value })} /></Field>
                <Button type="submit">Request appointment</Button>
                <Button type="button" variant="outline" onClick={() => void act(() =>
                  api("/wellbeing/consents", { method: "POST", body: JSON.stringify({
                    consent_type: "share_with_psychologist", granted: true,
                    psychologist_id: p.id }) }),
                  "You consented to share screening results with this psychologist. You can revoke anytime below.")}>
                  Consent to share my screening results</Button>
                <Button type="button" variant="ghost" onClick={() => void act(() =>
                  api("/wellbeing/consents", { method: "POST", body: JSON.stringify({
                    consent_type: "share_with_psychologist", granted: false,
                    psychologist_id: p.id }) }), "Sharing consent revoked.")}>
                  Revoke sharing consent</Button>
              </form>)}
          </article>))}
      </div>

      {user?.role === "STUDENT" && mine.data && mine.data.items.length > 0 && (
        <section className="mt-10" aria-labelledby="my-appts">
          <h2 id="my-appts" className="text-lg font-bold text-[#0A2540]">My appointments</h2>
          <ul className="mt-3 divide-y divide-[#DCE8F7] rounded-2xl border border-[#DCE8F7] bg-white">
            {mine.data.items.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
                <span><strong>{a.psychologist_name}</strong> · {fmtDate(a.starts_at)}</span>
                <span className="flex items-center gap-2"><StatusBadge status={a.status} />
                  {(a.status === "PENDING" || a.status === "CONFIRMED") && (
                    <Button variant="outline" onClick={() => void act(() =>
                      api(`/wellbeing/appointments/${a.id}/decision`, { method: "POST",
                        body: JSON.stringify({ decision: "cancel" }) }),
                      "Appointment cancelled.")}>Cancel</Button>)}
                </span></li>))}
          </ul>
        </section>)}

      {user?.role === "STUDENT" && instrument && (
        <section className="mt-12 rounded-2xl border border-[#DCE8F7] bg-white p-6"
          aria-labelledby="screening-h">
          <h2 id="screening-h" className="text-lg font-bold text-[#0A2540]">
            Voluntary wellbeing screening</h2>
          <p className="mt-1 text-sm text-[#5B7290]">{instrument.note}</p>
          <div className="mt-4 flex gap-2" role="tablist" aria-label="Screening instrument">
            {instruments.data?.instruments.map((i) => (
              <Button key={i.code} variant={i.code === instrumentCode ? "primary" : "outline"}
                onClick={() => { setInstrumentCode(i.code); setAnswers({}); setResult(null); }}>
                {i.name}</Button>))}
          </div>
          <p className="mt-4 font-medium">{instrument.intro}</p>
          <form className="mt-3 space-y-4" onSubmit={(e) => {
            e.preventDefault(); submitScreening.mutate();
          }}>
            {instrument.questions.map((q, qi) => (
              <fieldset key={qi} className="rounded-xl border border-[#DCE8F7] p-4">
                <legend className="px-1 text-sm font-semibold">{qi + 1}. {q}</legend>
                <div className="mt-2 flex flex-wrap gap-2">
                  {instrument.options.map((option, oi) => (
                    <label key={oi} className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#DCE8F7] px-3 py-2 text-sm hover:bg-[#F5F9FF]">
                      <input type="radio" name={`q${qi}`} checked={answers[qi] === oi}
                        onChange={() => setAnswers({ ...answers, [qi]: oi })} />{option}
                    </label>))}
                </div>
              </fieldset>))}
            <ConsentBlock consent={consent} onConsent={setConsent}
              guardianConsent={guardianConsent} onGuardianConsent={setGuardianConsent}
              onWithdraw={() => { setConsent(false); setGuardianConsent(false); }} />
            <Button type="submit" disabled={!consent || submitScreening.isPending ||
              Object.keys(answers).length < instrument.questions.length}>
              Submit screening</Button>
          </form>
          {result && (
            <div className="mt-5 rounded-xl bg-[#EFF6FF] p-4" role="status">
              <p className="font-bold text-[#0A2540]">{result.instrument} score:
                {result.total_score} ({result.score_band})</p>
              <p className="mt-1 text-sm">{result.interpretation}</p>
              {result.safety_guidance && (
                <div className="mt-3 rounded-xl bg-red-50 p-4 text-red-900" role="alert">
                  <p className="font-bold">{result.safety_guidance.message}</p>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                    {result.safety_guidance.steps.map((s) => <li key={s}>{s}</li>)}
                  </ul>
                  <p className="mt-2 text-sm font-semibold">
                    Crisis contacts: {result.safety_guidance.crisis_contacts}{" "}
                    <Link href="/crisis" className="underline">Open crisis guidance</Link></p>
                  <p className="mt-1 text-xs">{result.safety_guidance.note}</p>
                </div>)}
            </div>)}
          {myScreenings.data && myScreenings.data.items.length > 0 && (
            <div className="mt-6">
              <h3 className="font-bold">Your screening history (only you can see this)</h3>
              <ul className="mt-2 space-y-1 text-sm text-[#5B7290]">
                {myScreenings.data.items.map((s) => (
                  <li key={s.id}>{s.instrument}: {s.total_score} ({s.score_band}) ·
                    {fmtDate(s.created_at)}</li>))}
              </ul>
            </div>)}
        </section>)}
      {!user && <p className="mt-8 text-sm"><Badge>Students</Badge> Log in as a student to
        request appointments or complete voluntary screening.</p>}
    </div>
  );
}
