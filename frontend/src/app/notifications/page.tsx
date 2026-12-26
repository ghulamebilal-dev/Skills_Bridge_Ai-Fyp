"use client";
/** Notifications for every role, inside that role's Phase 02 shell. */
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import { api } from "@/lib/api";
import { RequireRole, useAuth } from "@/lib/auth";
import { fmtDateTime, type NotificationItem } from "@/lib/phase02";
import { EmptyNote, RoleShell, SectionCard, type Role } from "@/components/role-shell";
import { Button, ErrorState, Spinner } from "@/components/ui";

function Inner() {
  const queryClient = useQueryClient();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["notifications-page"],
    queryFn: () => api<{ items: NotificationItem[]; unread: number }>("/notifications"),
    retry: 1,
  });
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["notifications-page"] });
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
  };
  const markRead = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: invalidate,
  });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: invalidate,
  });
  const unread = data?.unread ?? 0;
  return (
    <SectionCard title="All notifications"
      subtitle={unread > 0 ? `${unread} unread` : "You're all caught up"}
      action={unread > 0 ? (
        <Button type="button" variant="outline" disabled={markAll.isPending}
          onClick={() => markAll.mutate()}>
          <CheckCheck className="h-4 w-4" aria-hidden /> Mark all read
        </Button>
      ) : undefined}>
      {isLoading && <Spinner label="Loading notifications…" />}
      {isError && (
        <ErrorState message={(error as Error).message}
          onRetry={() => void refetch()} />)}
      {data && data.items.length === 0 && (
        <EmptyNote>
          No notifications yet. Booking, verification and account updates will
          appear here.
        </EmptyNote>
      )}
      <ul className="space-y-3">
        {(data?.items ?? []).map((n) => (
          <li key={n.id}
            className={`flex gap-3 rounded-2xl border p-4 ${n.is_read
              ? "border-[#DCE8F7] bg-white" : "border-[#9fd0ff] bg-[#F5F9FF]"}`}>
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#EFF6FF] text-[#0077e6]">
              <Bell className="h-5 w-5" aria-hidden />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-semibold text-[#0F2A44]">{n.title}</span>
              {n.body && <span className="mt-0.5 block text-sm text-[#33507a]">{n.body}</span>}
              <span className="mt-1 flex flex-wrap items-center gap-3 text-xs text-[#5B7290]">
                <span>{fmtDateTime(n.created_at)}</span>
                {n.link && (
                  <Link href={n.link}
                    className="font-semibold text-[#0077e6] hover:underline">Open</Link>)}
                {!n.is_read && (
                  <button type="button" disabled={markRead.isPending}
                    onClick={() => markRead.mutate(n.id)}
                    className="font-semibold text-[#0077e6] hover:underline">
                    Mark read</button>)}
              </span>
            </span>
            {!n.is_read && (
              <span aria-label="Unread"
                className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-[#2563EB]" />
            )}
          </li>
        ))}
      </ul>
    </SectionCard>
  );
}

export default function NotificationsPage() {
  const { user, loading } = useAuth();
  if (loading || !user) {
    return (
      <RequireRole roles={["STUDENT", "TEACHER", "ADMIN", "PSYCHOLOGIST", "RESEARCHER"]}>
        <Inner />
      </RequireRole>
    );
  }
  return (
    <RoleShell role={user.role as Role} title="Notifications"
      subtitle="Updates about your account, bookings and verification.">
      <Inner />
    </RoleShell>
  );
}
