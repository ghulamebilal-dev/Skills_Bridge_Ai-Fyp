"use client";
/** Admin audit logs: every mutating admin/auth action, newest first. */
import { useQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner } from "@/components/ui";

interface AuditLog {
  id: string; actor_id?: string | null; action: string;
  entity_type: string; entity_id?: string | null; detail?: string | null;
  created_at: string;
}

function Inner() {
  const q = useQuery({
    queryKey: ["admin", "audit-logs"],
    queryFn: () => api<{ items: AuditLog[] }>("/admin/audit-logs?page_size=100"),
  });
  return (
    <RoleShell role="ADMIN" title="Audit Logs"
      subtitle="Registration, login, verification, moderation and account actions — recorded server-side."
      nav={ADMIN_NAV}>
      <SectionCard title="Recent activity">
        {q.isLoading && <Spinner label="Loading audit logs…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {q.data && q.data.items.length === 0 && <EmptyNote>No audit events recorded yet.</EmptyNote>}
        <ul className="divide-y divide-[#e3eefb]">
          {(q.data?.items ?? []).map((log) => (
            <li key={log.id} className="flex flex-wrap items-start justify-between gap-3 py-3.5">
              <div className="min-w-0">
                <p className="flex items-center gap-2 font-semibold text-[#0a2540]">
                  <ScrollText className="h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                  {log.action}
                </p>
                <p className="mt-0.5 text-sm text-[#47617f]">
                  {log.entity_type}{log.detail ? ` · ${log.detail}` : ""}
                </p>
              </div>
              <time className="text-sm text-[#47617f]" dateTime={log.created_at}>
                {new Date(log.created_at).toLocaleString()}
              </time>
            </li>
          ))}
        </ul>
      </SectionCard>
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["ADMIN"]}><Inner /></RequireRole>;
}
