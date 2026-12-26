"use client";
import { use } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, pkr } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { STUDENT_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { Button, EmptyState, ErrorState } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";
interface EventDetail { id: string; title: string; description?: string;
  starts_at?: string; price_pkr?: number; capacity?: number; registered?: boolean }
function Inner({ id }: { id: string }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["event", id], retry: false,
    queryFn: () => api<EventDetail>(`/events/${id}`) });
  const register = useMutation({
    mutationFn: () => api(`/events/${id}/register`, { method: "POST", body: "{}" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["event", id] }),
  });
  const d = q.data;
  return (
    <RoleShell role="STUDENT" title="Event" subtitle="Workshop and seminar details." nav={STUDENT_NAV}>
      <SectionCard title={d?.title ?? "Event"}>
        {q.isLoading && <Skeleton rows={2} label="Loading event…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        {d && (
          <div className="space-y-3 text-sm text-[#475569]">
            {d.description && <p>{d.description}</p>}
            {d.starts_at && <p>Starts: {new Date(d.starts_at).toLocaleString("en-PK")}</p>}
            <p>{d.price_pkr ? pkr(d.price_pkr) : "Free"}
              {d.capacity != null ? ` · capacity ${d.capacity}` : ""}</p>
            {d.registered
              ? <p className="font-semibold text-[#16A34A]">You are registered. Your certificate is issued after attendance.</p>
              : <Button disabled={register.isPending} onClick={() => register.mutate()}>
                  {register.isPending ? "Registering…" : "Register"}</Button>}
            {register.isError && <ErrorState message={(register.error as Error).message} />}
          </div>)}
        {!q.isLoading && !q.isError && !d && (
          <EmptyState title="Event not found" body="This event may have been removed." />)}
      </SectionCard>
    </RoleShell>
  );
}
export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireRole roles={["STUDENT"]}><Inner id={id} /></RequireRole>;
}
