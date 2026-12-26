"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { EmptyState, ErrorState, StatusBadge } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

interface Row { id?: string; [key: string]: unknown }
function Inner() {
  const q = useQuery({ queryKey: ["admin/reports"], retry: false,
    queryFn: () => api<{ items?: Row[] } | Row[]>("/admin/reports") });
  const items: Row[] = Array.isArray(q.data) ? q.data : q.data?.items ?? [];
  return (
    <RoleShell role="ADMIN" title="Reports" subtitle="Operational metadata only — never wellbeing content." nav={ADMIN_NAV}>
      <SectionCard title="Reports">
        {q.isLoading && <Skeleton rows={3} label="Loading reports…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {q.data && items.length === 0 && (
          <EmptyState title="No reports data yet" body="Nothing to show yet. The full admin console section is at /admin#reports." />)}
        {items.length > 0 && (
          <ul className="divide-y divide-[#EFF6FF]">
            {items.map((it, i) => (
              <li key={it.id ?? i} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="font-medium text-[#0B1F4B]">{String(it.full_name ?? it.title ?? it.action ?? it.email ?? it.name ?? "Record")}</span>
                {typeof it.status === "string" && <StatusBadge status={it.status} />}
              </li>))}
          </ul>)}
      </SectionCard>
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["ADMIN"]}><Inner /></RequireRole>;
}
