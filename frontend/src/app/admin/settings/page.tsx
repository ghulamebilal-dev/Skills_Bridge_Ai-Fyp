"use client";
/** Admin system settings: honest read-only view of env-managed config.
 * Secrets are never shown; changes happen in the server .env + restart. */
import { useQuery } from "@tanstack/react-query";
import { Settings } from "lucide-react";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { ADMIN_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner, StatusBadge } from "@/components/ui";
import { ProfileForm, SettingsInner } from "@/components/phase02";

interface AdminSettings {
  llm_configured?: boolean; payments_live_enabled?: boolean; note?: string;
  model_registry?: unknown;
}

function Inner() {
  const q = useQuery({
    queryKey: ["admin", "settings"],
    queryFn: () => api<AdminSettings>("/admin/settings"),
  });
  const rows: [string, string, string][] = [
    ["AI / LLM provider", q.data?.llm_configured ? "CONFIGURED" : "NOT CONFIGURED",
      "Set LLM_PROVIDER, LLM_BASE_URL, LLM_API_KEY and LLM_MODEL in the server .env. Without it, AI features run in clearly-labelled fallback mode."],
    ["Payments mode", q.data?.payments_live_enabled ? "LIVE" : "TEST / SANDBOX",
      "Live payments require PAYMENTS_LIVE_ENABLED=true plus your own provider keys. Test mode never moves real money."],
    ["Email (SMTP)", "ENV-MANAGED",
      "Set SMTP_HOST, SMTP_PORT, SMTP_USER and SMTP_PASSWORD for real verification and reset emails. Without SMTP, dev tokens are shown only when EXPOSE_DEV_TOKENS=true."],
    ["Database", "ENV-MANAGED",
      "DATABASE_URL selects PostgreSQL in production (Docker Compose) or SQLite for local evaluation."],
  ];
  return (
    <RoleShell role="ADMIN" title="System Settings"
      subtitle="Platform configuration status. Secrets stay on the server and are never displayed here."
      nav={ADMIN_NAV}>
      <SectionCard title="Configuration status"
        subtitle="These settings are environment-managed for security; edit the server .env and restart to change them.">
        {q.isLoading && <Spinner label="Loading settings…" />}
        {q.isError && <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />}
        <ul className="space-y-3">
          {rows.map(([label, status, help]) => (
            <li key={label} className="rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
              <p className="flex flex-wrap items-center justify-between gap-2 font-bold text-[#0a2540]">
                <span className="flex items-center gap-2">
                  <Settings className="h-5 w-5 text-[#0077e6]" aria-hidden /> {label}
                </span>
                <StatusBadge status={status.replaceAll(" ", "_")} />
              </p>
              <p className="mt-1 text-sm text-[#47617f]">{help}</p>
            </li>
          ))}
        </ul>
        {q.data?.note && <p className="mt-4 text-sm text-[#47617f]">{q.data.note}</p>}
      </SectionCard>
      <ProfileForm role="ADMIN" />
      <SettingsInner role="ADMIN" />
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["ADMIN"]}><Inner /></RequireRole>;
}
