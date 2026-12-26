"use client";
/** SCR-P06: crisis guidance from admin-managed verified contacts (API-078).
 *  Works without any model; static fallback copy if the API is unreachable. */
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { HeartHandshake, Phone } from "lucide-react";
import { getCrisisContacts } from "@/lib/api";
import { EmptyState, ErrorState } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

export default function CrisisPage() {
  const q = useQuery({ queryKey: ["crisis-contacts"], retry: false,
    queryFn: getCrisisContacts });
  const contacts = q.data?.items ?? q.data?.contacts ?? [];
  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <div className="rounded-2xl border border-teal-200 bg-[#F0FDFA] p-7">
        <HeartHandshake className="h-10 w-10 text-[#0F766E]" aria-hidden />
        <h1 className="mt-3 text-3xl font-extrabold text-[#0B1F4B]">You are not alone</h1>
        <p className="mt-2 text-[#475569]">
          If you might act on thoughts of harming yourself, please contact one of
          the verified helplines below right now, go to your nearest emergency
          department, or tell someone you trust. If someone else is in immediate
          danger, call your local emergency number.
        </p>
      </div>

      <h2 className="mt-8 text-xl font-bold text-[#0B1F4B]">Verified helplines and campus contacts</h2>
      <div className="mt-4">
        {q.isLoading && <Skeleton rows={3} label="Loading crisis contacts…" />}
        {q.isError && (
          <ErrorState
            message="We could not load the verified contact list. Please use your campus counselling service or local emergency number, and try again."
            onRetry={() => void q.refetch()} />)}
        {q.data && contacts.length === 0 && (
          <EmptyState title="No contacts published yet"
            body="Verified helplines are managed by the platform admin and will appear here. In an emergency, call your local emergency number." />)}
        {contacts.length > 0 && (
          <ul className="space-y-3">
            {contacts.map((c, i) => (
              <li key={c.id ?? i}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DBEAFE] bg-white p-5">
                <div>
                  <p className="font-bold text-[#0B1F4B]">{c.name}</p>
                  {c.detail && <p className="text-sm text-[#475569]">{c.detail}</p>}
                  {c.url && (
                    <a href={c.url} target="_blank" rel="noreferrer"
                      className="text-sm font-semibold text-[#2563EB] hover:underline">{c.url}</a>)}
                </div>
                {c.phone && (
                  <a href={`tel:${c.phone.replace(/[^+0-9]/g, "")}`}
                    className="inline-flex items-center gap-2 rounded-[10px] bg-[#DC2626] px-4 py-2 font-semibold text-white">
                    <Phone className="h-4 w-4" aria-hidden /> {c.phone}
                  </a>)}
              </li>))}
          </ul>)}
        {q.data?.note && <p className="mt-3 text-sm text-[#475569]">{q.data.note}</p>}
      </div>

      <p className="mt-8 text-sm text-[#475569]">
        Students can also reach verified psychologists through{" "}
        <Link href="/student/support" className="font-semibold text-[#0F766E] hover:underline">
          Student Support</Link>. Screening on SkillBridge AI is not a diagnosis.
      </p>
    </div>
  );
}
