"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { TEACHER_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { EmptyState, ErrorState, StatusBadge } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

interface Row { id?: string; [key: string]: unknown }
function Inner() {
  const q = useQuery({ queryKey: ["expert/students"], retry: false,
    queryFn: () => api<{ items?: Row[] } | Row[]>("/experts/me/students") });
  const items: Row[] = Array.isArray(q.data) ? q.data : q.data?.items ?? [];
  return (
    <RoleShell role="TEACHER" title="Students" subtitle="Only students linked to you by enrollment, booking or registration. No wellbeing data." nav={TEACHER_NAV}>
      <SectionCard title="Students">
        {q.isLoading && <Skeleton rows={3} label="Loading students…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {q.data && items.length === 0 && (
          <EmptyState title="No linked students yet" body="Students appear here after they enroll, book or register with you." />)}
        {items.length > 0 && (
          <ul className="divide-y divide-[#EFF6FF]">
            {items.map((it, i) => (
              <li key={it.id ?? i} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="font-medium text-[#0B1F4B]">{String(it.full_name ?? it.name ?? "Student")}</span>
                {typeof it.status === "string" && <StatusBadge status={it.status} />}
              </li>))}
          </ul>)}
      </SectionCard>
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["TEACHER"]}><Inner /></RequireRole>;
}
