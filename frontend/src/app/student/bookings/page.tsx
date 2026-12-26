"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { STUDENT_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { EmptyState, ErrorState, StatusBadge } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

interface Row { id?: string; [key: string]: unknown }
function Inner() {
  const q = useQuery({ queryKey: ["student/bookings"], retry: false,
    queryFn: () => api<{ items?: Row[] } | Row[]>("/bookings/mine") });
  const items: Row[] = Array.isArray(q.data) ? q.data : q.data?.items ?? [];
  return (
    <RoleShell role="STUDENT" title="Bookings" subtitle="Upcoming and past trials, classes and consultations." nav={STUDENT_NAV}>
      <SectionCard title="Bookings">
        {q.isLoading && <Skeleton rows={3} label="Loading bookings…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {q.data && items.length === 0 && (
          <EmptyState title="No bookings yet" body="Book a free trial from a teacher profile and it will show up here." />)}
        {items.length > 0 && (
          <ul className="divide-y divide-[#EFF6FF]">
            {items.map((it, i) => (
              <li key={it.id ?? i} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="font-medium text-[#0B1F4B]">{String(it.service_title ?? it.title ?? "Booking") + (it.starts_at ? ` · ${new Date(String(it.starts_at)).toLocaleString("en-PK")}` : "")}</span>
                {typeof it.status === "string" && <StatusBadge status={it.status} />}
              </li>))}
          </ul>)}
      </SectionCard>
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["STUDENT"]}><Inner /></RequireRole>;
}
