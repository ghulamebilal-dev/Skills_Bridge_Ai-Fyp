"use client";
/** Admin webhook delivery ledger: signed provider events (Stripe etc.) and
 * their de-duplication outcome. Only validated events are recorded. */
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { Badge, ErrorState, Spinner } from "@/components/ui";

interface HookRow {
  id: string; provider: string; event_id: string; event_type: string;
  status: string; detail?: string | null; created_at: string;
}
interface HooksResponse { items: HookRow[]; total: number; page: number; page_size: number }

function tone(status: string): "mint" | "amber" | "red" | "grey" {
  if (status === "processed") return "mint";
  if (status === "ignored") return "grey";
  if (status === "processing") return "amber";
  return "red";
}

function Inner() {
  const q = useQuery({
    queryKey: ["admin-webhook-events"],
    queryFn: () => api<HooksResponse>("/admin/webhook-events?page_size=100"),
  });
  return (
    <RoleShell role="ADMIN" title="Webhook Events"
      subtitle="Signed provider webhooks recorded after signature verification, with idempotent duplicate protection."
      nav={ADMIN_NAV}>
      <SectionCard title="Event ledger"
        subtitle="Unverified or spoofed requests are rejected before any row is written.">
        {q.isLoading && <Spinner label="Loading webhook events…" />}
        {q.isError && <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />}
        {q.data && q.data.items.length === 0 && (
          <EmptyNote>
            No signed webhook events recorded yet. Configure STRIPE_WEBHOOK_SECRET and point
            the Stripe test webhook at /api/v1/payments/webhook/stripe.
          </EmptyNote>
        )}
        {q.data && q.data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead>
                <tr className="border-b border-[#e3eefb] text-xs uppercase tracking-wide text-[#5B7290]">
                  <th className="py-2 pr-4">Received</th>
                  <th className="py-2 pr-4">Provider</th>
                  <th className="py-2 pr-4">Event</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e3eefb]">
                {q.data.items.map((h) => (
                  <tr key={h.id}>
                    <td className="py-3 pr-4 whitespace-nowrap text-[#47617f]">
                      {new Date(h.created_at).toLocaleString()}
                    </td>
                    <td className="py-3 pr-4 font-medium text-[#0a2540]">{h.provider}</td>
                    <td className="py-3 pr-4">
                      <span className="block font-mono text-xs text-[#0077e6]">{h.event_type}</span>
                      <span className="block break-all text-xs text-[#47617f]">{h.event_id}</span>
                    </td>
                    <td className="py-3 pr-4"><Badge tone={tone(h.status)}>{h.status}</Badge></td>
                    <td className="max-w-[280px] break-words py-3 text-xs text-[#47617f]">
                      {h.detail ?? "—"}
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
