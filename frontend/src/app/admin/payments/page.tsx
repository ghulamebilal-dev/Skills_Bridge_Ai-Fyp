"use client";
/** Admin payments ledger: provider transactions, refunds and momentum.
 * Read-only operational view — never exposes card data or provider secrets. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ReceiptText, RotateCcw, Wallet } from "lucide-react";
import { api, pkr } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, EmptyNote, RoleShell, SectionCard, StatCard } from "@/components/role-shell";
import { Badge, ErrorState, Select, Spinner, StatusBadge } from "@/components/ui";

interface TxnRow {
  id: string; payer_id: string; payer_name?: string | null;
  payer_email?: string | null; booking_id?: string | null;
  course_service_id?: string | null; amount_pkr: number; refunded_pkr: number;
  status: string; provider: string; mode: string; is_sandbox: boolean;
  description?: string | null; provider_reference: string;
  provider_payment_reference?: string | null; created_at: string;
}
interface ProviderSummary {
  provider: string; mode: string; count: number; gross_pkr: number;
  refunded_pkr: number; pending_pkr: number;
}
interface PaymentsResponse {
  items: TxnRow[]; total: number; page: number; page_size: number;
  summary: {
    gross_settled_pkr: number; refunded_pkr: number; net_pkr: number;
    pending_pkr: number; failed_count: number; transactions: number;
    by_provider: Record<string, ProviderSummary>;
  };
}

function Inner() {
  const [status, setStatus] = useState("");
  const q = useQuery({
    queryKey: ["admin-payments", status],
    queryFn: () => api<PaymentsResponse>(
      `/admin/payments?page_size=100${status ? `&status=${status}` : ""}`),
  });
  const summary = q.data?.summary;
  const providers = Object.values(summary?.by_provider ?? {});
  return (
    <RoleShell role="ADMIN" title="Payments & Refunds"
      subtitle="Provider transactions ledger — sandbox, test and live modes distinguished. No card data is stored."
      nav={ADMIN_NAV}>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Settled gross" value={pkr(summary?.gross_settled_pkr ?? 0)}
          sub="Succeeded + partially refunded" icon={Wallet} />
        <StatCard label="Refunded" value={pkr(summary?.refunded_pkr ?? 0)}
          sub="All recorded refunds" icon={RotateCcw} tone="amber" />
        <StatCard label="Net settled" value={pkr(summary?.net_pkr ?? 0)}
          sub="Gross minus refunds" icon={ReceiptText} tone="green" />
        <StatCard label="Pending / failed"
          value={`${pkr(summary?.pending_pkr ?? 0)} / ${summary?.failed_count ?? 0}`}
          sub={`${summary?.transactions ?? 0} transactions total`} icon={ReceiptText} />
      </div>

      {providers.length > 0 && (
        <SectionCard title="By provider"
          subtitle="Sandbox and test-mode rows never represent real money.">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {providers.map((p) => (
              <div key={p.provider} className="rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
                <p className="flex flex-wrap items-center justify-between gap-2 font-bold text-[#0a2540]">
                  <span>{p.provider}</span>
                  <Badge tone={p.mode === "live" ? "mint" : p.mode === "test" ? "amber" : "grey"}>
                    {p.mode}
                  </Badge>
                </p>
                <p className="mt-2 text-sm text-[#47617f]">
                  {p.count} transactions · gross {pkr(p.gross_pkr)} · refunded {pkr(p.refunded_pkr)} ·
                  pending {pkr(p.pending_pkr)}
                </p>
              </div>
            ))}
          </div>
        </SectionCard>
      )}

      <SectionCard title="Transactions"
        subtitle="Newest first. Refunds are handled through the provider or signed webhooks."
        action={
          <label className="flex items-center gap-2 text-sm text-[#47617f]">
            Status
            <Select value={status} onChange={(e) => setStatus(e.target.value)}
              className="w-44">
              <option value="">All statuses</option>
              <option value="PENDING">Pending</option>
              <option value="SUCCEEDED">Succeeded</option>
              <option value="PARTIALLY_REFUNDED">Partially refunded</option>
              <option value="REFUNDED">Refunded</option>
              <option value="FAILED">Failed</option>
            </Select>
          </label>
        }>
        {q.isLoading && <Spinner label="Loading payments…" />}
        {q.isError && <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />}
        {q.data && q.data.items.length === 0 && (
          <EmptyNote>No transactions match this filter yet.</EmptyNote>)}
        {q.data && q.data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] text-left text-sm">
              <thead>
                <tr className="border-b border-[#e3eefb] text-xs uppercase tracking-wide text-[#5B7290]">
                  <th className="py-2 pr-4">Created</th>
                  <th className="py-2 pr-4">Payer</th>
                  <th className="py-2 pr-4">Amount</th>
                  <th className="py-2 pr-4">Refunded</th>
                  <th className="py-2 pr-4">Provider / mode</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Reference</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e3eefb]">
                {q.data.items.map((t) => (
                  <tr key={t.id}>
                    <td className="py-3 pr-4 text-[#47617f]">
                      {new Date(t.created_at).toLocaleString()}
                    </td>
                    <td className="py-3 pr-4">
                      <span className="block font-semibold text-[#0a2540]">
                        {t.payer_name ?? t.payer_id}
                      </span>
                      <span className="block text-xs text-[#47617f]">
                        {t.payer_email ?? "—"}
                      </span>
                    </td>
                    <td className="py-3 pr-4 font-semibold text-[#0a2540]">
                      {pkr(t.amount_pkr)}
                      <span className="block text-xs font-normal text-[#47617f]">
                        {t.description ?? "—"}
                      </span>
                    </td>
                    <td className="py-3 pr-4 text-[#47617f]">{pkr(t.refunded_pkr)}</td>
                    <td className="py-3 pr-4">
                      <span className="block font-medium text-[#0a2540]">{t.provider}</span>
                      <Badge tone={t.mode === "live" ? "mint" : t.mode === "test" ? "amber" : "grey"}>
                        {t.mode}
                      </Badge>
                    </td>
                    <td className="py-3 pr-4"><StatusBadge status={t.status} /></td>
                    <td className="max-w-[220px] break-all py-3 font-mono text-xs text-[#47617f]">
                      {t.provider_payment_reference ?? t.provider_reference}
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
