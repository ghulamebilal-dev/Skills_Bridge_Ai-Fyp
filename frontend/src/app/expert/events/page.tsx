"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { TEACHER_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { EmptyState, ErrorState, StatusBadge } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

interface Row { id?: string; [key: string]: unknown }
function Inner() {
  const q = useQuery({ queryKey: ["expert/events"], retry: false,
    queryFn: () => api<{ items?: Row[] } | Row[]>("/events/mine") });
  const items: Row[] = Array.isArray(q.data) ? q.data : q.data?.items ?? [];
  return (
    <RoleShell role="TEACHER" title="Events" subtitle="Workshops and seminars you host." nav={TEACHER_NAV}>
      <SectionCard title="Events">
        {q.isLoading && <Skeleton rows={3} label="Loading events…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {q.data && items.length === 0 && (
          <EmptyState title="No events yet" body="Create a workshop or seminar and it will appear here with attendance and certificates." />)}
        {items.length > 0 && (
          <ul className="divide-y divide-[#EFF6FF]">
            {items.map((it, i) => (
              <li key={it.id ?? i} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="font-medium text-[#0B1F4B]">{String(it.title ?? "Event") + (it.starts_at ? ` · ${new Date(String(it.starts_at)).toLocaleString("en-PK")}` : "")}</span>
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
