"use client";
/** Admin transactional email delivery ledger. Bodies and tokens are never
 * stored; this view shows template, recipient, status, attempts and errors. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Mail, MailCheck, MailWarning } from "lucide-react";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, EmptyNote, RoleShell, SectionCard, StatCard } from "@/components/role-shell";
import { Badge, ErrorState, Select, Spinner } from "@/components/ui";

interface DeliveryRow {
  id: string; user_id?: string | null; to_email: string; template: string;
  subject: string; status: string; attempts: number; max_attempts?: number;
  last_error?: string | null; sent_at?: string | null;
  delivered_at?: string | null; bounced_at?: string | null;
  complained_at?: string | null; next_attempt_at?: string | null;
  created_at: string;
}
interface DeliveriesResponse {
  items: DeliveryRow[]; total: number; page: number; page_size: number;
  summary: {
    sent: number; failed: number; queued: number;
    processing?: number; retrying?: number; delivered?: number;
    bounced?: number; complained?: number;
  };
  note?: string;
}

const STATUS_OPTIONS = [
  "queued", "processing", "retrying", "sent", "delivered",
  "bounced", "complained", "failed",
];

function tone(status: string): "mint" | "amber" | "red" {
  if (status === "sent" || status === "delivered") return "mint";
  if (status === "queued" || status === "processing" || status === "retrying") return "amber";
  return "red";
}

function Inner() {
  const [status, setStatus] = useState("");
  const q = useQuery({
    queryKey: ["admin-email-deliveries", status],
    queryFn: () => api<DeliveriesResponse>(
      `/admin/email-deliveries?page_size=100${status ? `&status=${status}` : ""}`),
  });
  const summary = q.data?.summary;
  return (
    <RoleShell role="ADMIN" title="Email Deliveries"
      subtitle="Transactional email status from the live SMTP service — retries, failures and delivery tracking."
      nav={ADMIN_NAV}>
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Sent" value={String(summary?.sent ?? 0)}
          sub={`SMTP accepted · ${summary?.delivered ?? 0} provider-delivered`} icon={MailCheck} tone="green" />
        <StatCard label="Failed" value={String(summary?.failed ?? 0)}
          sub={`${summary?.bounced ?? 0} bounced · ${summary?.complained ?? 0} complained`} icon={MailWarning} tone="amber" />
        <StatCard label="Queued" value={String(summary?.queued ?? 0)}
          sub={`${summary?.processing ?? 0} processing · ${summary?.retrying ?? 0} retrying`} icon={Mail} />
      </div>

      <SectionCard title="Delivery ledger"
        subtitle={q.data?.note ?? "No message bodies or tokens are stored."}
        action={
          <label className="flex items-center gap-2 text-sm text-[#47617f]">
            Status
            <Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-40">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((s) => (
                <option key={s} value={s}>{s[0].toUpperCase() + s.slice(1)}</option>
              ))}
            </Select>
          </label>
        }>
        {q.isLoading && <Spinner label="Loading email deliveries…" />}
        {q.isError && <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />}
        {q.data && q.data.items.length === 0 && (
          <EmptyNote>
            No email deliveries recorded yet. Auth emails record a failed row when
            SMTP is not configured — never a fake sent status.
          </EmptyNote>
        )}
        {q.data && q.data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead>
                <tr className="border-b border-[#e3eefb] text-xs uppercase tracking-wide text-[#5B7290]">
                  <th className="py-2 pr-4">Created</th>
                  <th className="py-2 pr-4">Recipient</th>
                  <th className="py-2 pr-4">Template / subject</th>
                  <th className="py-2 pr-4">Attempts</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Last error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e3eefb]">
                {q.data.items.map((d) => (
                  <tr key={d.id}>
                    <td className="py-3 pr-4 whitespace-nowrap text-[#47617f]">
                      {new Date(d.created_at).toLocaleString()}
                    </td>
                    <td className="py-3 pr-4 break-all font-medium text-[#0a2540]">{d.to_email}</td>
                    <td className="py-3 pr-4">
                      <span className="block font-mono text-xs text-[#0077e6]">{d.template}</span>
                      <span className="block text-[#33507a]">{d.subject}</span>
                    </td>
                    <td className="py-3 pr-4 text-[#47617f]">
                      {d.attempts}{d.max_attempts ? ` / ${d.max_attempts}` : ""}
                    </td>
                    <td className="py-3 pr-4"><Badge tone={tone(d.status)}>{d.status}</Badge></td>
                    <td className="max-w-[280px] break-words py-3 text-xs text-[#47617f]">
                      {d.last_error ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </RoleShell>
  );
}

export default function Page() {
  return <RequireRole roles={["ADMIN"]}><Inner /></RequireRole>;
}
