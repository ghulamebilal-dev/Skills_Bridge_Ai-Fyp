"use client";
/** Admin content management: course/service listing moderation. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, pkr, type Service } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { Button, ErrorState, Spinner, StatusBadge } from "@/components/ui";

type Listing = Service & { teacher_name?: string; teacher_verification?: string };

function Inner() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const listings = useQuery({
    queryKey: ["admin", "listings"],
    queryFn: () => api<{ items: Listing[] }>("/admin/listings?status=PENDING_REVIEW"),
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      api(`/admin/listings/${id}/decision`, {
        method: "POST", body: JSON.stringify({ decision }),
      }),
    onSuccess: (_r, vars) => {
      setNotice(vars.decision === "approve" ? "Listing approved and now public."
        : "Listing rejected. The teacher has been notified.");
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
    onError: (e) => setNotice(e instanceof Error ? e.message : "Decision failed."),
  });
  return (
    <RoleShell role="ADMIN" title="Content Management"
      subtitle="Review teacher courses, services, workshops and seminars before they go public."
      nav={ADMIN_NAV}>
      {notice && <p role="status" className="rounded-2xl border border-[#c9def7] bg-[#eff6ff] px-4 py-3 text-sm font-medium text-[#062a6e]">{notice}</p>}
      <SectionCard title="Listings awaiting moderation">
        {listings.isLoading && <Spinner label="Loading listings…" />}
        {listings.isError && <ErrorState message={(listings.error as Error).message} onRetry={() => void listings.refetch()} />}
        {listings.data && listings.data.items.length === 0 && (
          <EmptyNote>No listings are waiting for moderation. New teacher courses and services will appear here.</EmptyNote>
        )}
        <ul className="space-y-3">
          {(listings.data?.items ?? []).map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
              <div className="min-w-0 max-w-2xl">
                <p className="flex flex-wrap items-center gap-2 font-bold text-[#0a2540]">
                  {s.title}
                  <span className="rounded-full bg-[#eff6ff] px-2.5 py-0.5 text-xs font-semibold text-[#0077e6]">{s.kind}</span>
                  <StatusBadge status={s.status} />
                </p>
                <p className="mt-0.5 text-sm text-[#47617f]">
                  {s.teacher_name ?? "Teacher"} · {pkr(s.price_pkr)} · {s.duration_minutes} min
                </p>
                {s.description && <p className="mt-1 line-clamp-2 text-sm text-[#33507a]">{s.description}</p>}
              </div>
              <div className="flex gap-2">
                <Button type="button" disabled={decide.isPending}
                  onClick={() => decide.mutate({ id: s.id, decision: "approve" })}>Approve</Button>
                <Button type="button" variant="danger" disabled={decide.isPending}
                  onClick={() => decide.mutate({ id: s.id, decision: "reject" })}>Reject</Button>
              </div>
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
