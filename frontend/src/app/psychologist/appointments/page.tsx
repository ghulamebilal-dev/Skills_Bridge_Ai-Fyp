"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { PSYCHOLOGIST_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { EmptyState, ErrorState, StatusBadge } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

interface Row { id?: string; [key: string]: unknown }
function Inner() {
  const q = useQuery({ queryKey: ["psychologist/appointments"], retry: false,
    queryFn: () => api<{ items?: Row[] } | Row[]>("/wellbeing/appointments/mine") });
  const items: Row[] = Array.isArray(q.data) ? q.data : q.data?.items ?? [];
  return (
    <RoleShell role="PSYCHOLOGIST" title="Appointments" subtitle="Requests and confirmed sessions. Shared context is limited to what the student chose to share." nav={PSYCHOLOGIST_NAV}>
      <SectionCard title="Appointments">
        {q.isLoading && <Skeleton rows={3} label="Loading appointments…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {q.data && items.length === 0 && (
          <EmptyState title="No appointments yet" body="Student appointment requests will appear here to confirm or decline." />)}
        {items.length > 0 && (
          <ul className="divide-y divide-[#EFF6FF]">
            {items.map((it, i) => (
              <li key={it.id ?? i} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="font-medium text-[#0B1F4B]">{String(it.student_name ?? "Student") + (it.starts_at ? ` · ${new Date(String(it.starts_at)).toLocaleString("en-PK")}` : "")}</span>
                {typeof it.status === "string" && <StatusBadge status={it.status} />}
              </li>))}
          </ul>)}
      </SectionCard>
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["PSYCHOLOGIST"]}><Inner /></RequireRole>;
}
