"use client";
/** Phase 02 admin dashboard overview — real data from /phase02/dashboard,
 * including live system health (no invented uptime percentages). */
import Link from "next/link";
import {
  Activity, BookOpen, Cpu, Flag, FlaskConical, GraduationCap,
  HeartHandshake, Server, ShieldCheck, Users,
} from "lucide-react";
import { fmtDateTime, fmtUptime } from "@/lib/phase02";
import {
  EmptyNote, RoleShell, SectionCard, StatCard,
} from "@/components/role-shell";
import {
  DashboardState, NotificationsCard, QuickLinks, usePhase02Dashboard,
  VerificationManager, WelcomeBanner,
} from "@/components/phase02";

function HealthRow({ label, value }: { label: string; value: string }) {
  const ok = /^(ok|up|healthy|connected|online|running)$/i.test(value.trim());
  return (
    <li className="flex items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] px-4 py-3">
      <span className="flex items-center gap-2 text-sm font-semibold text-[#0a2540]">
        <Server className="h-4.5 w-4.5 text-[#0077e6]" aria-hidden /> {label}
      </span>
      <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-bold ${
        ok ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-900"}`}>
        <span aria-hidden className={`h-2 w-2 rounded-full ${ok ? "bg-emerald-500" : "bg-amber-500"}`} />
        {value}
      </span>
    </li>
  );
}

function Inner() {
  const q = usePhase02Dashboard();
  return (
    <DashboardState q={q}>
      {(d) => (
        <div className="space-y-6">
          <WelcomeBanner name={d.full_name}
            tagline="Oversee users, verification and platform health across SkillBridge AI." />

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <StatCard label="Total Users" icon={Users} href="/admin/users"
              value={String(d.counts?.total_users ?? 0)} sub="All accounts" />
            <StatCard label="Students" icon={GraduationCap} href="/admin/students"
              value={String(d.counts?.students ?? 0)} sub="Student accounts" />
            <StatCard label="Teachers" icon={BookOpen} href="/admin/teachers"
              value={String(d.counts?.teachers ?? 0)} sub="Teacher / expert accounts" />
            <StatCard label="Mentors" icon={FlaskConical} href="/admin/mentors"
              value={String(d.counts?.mentors ?? 0)} sub="Researcher / mentor accounts" />
            <StatCard label="Psychologists" icon={HeartHandshake} href="/admin/psychologists"
              value={String(d.counts?.psychologists ?? 0)} sub="Psychologist accounts" />
            <StatCard label="Pending Verification" icon={ShieldCheck}
              href="/admin/verification" tone="amber"
              value={String(d.counts?.pending_requests ?? 0)}
              sub="Requests awaiting review" />
          </div>

          <div className="grid items-start gap-6 xl:grid-cols-3">
            <SectionCard title="Recent Activity"
              subtitle="Latest platform activity"
              className="xl:col-span-2">
              {d.recent_activity.length === 0 ? (
                <EmptyNote>No recent activity recorded yet.</EmptyNote>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[480px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
                        <th className="py-2 pr-3 font-semibold">Activity</th>
                        <th className="py-2 pr-3 font-semibold">Detail</th>
                        <th className="py-2 font-semibold">When</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EFF6FF]">
                      {d.recent_activity.slice(0, 10).map((a, i) => (
                        <tr key={`${a.created_at}-${i}`}>
                          <td className="py-3 pr-3 font-semibold text-[#0a2540]">{a.title}</td>
                          <td className="py-3 pr-3 text-[#47617f]">{a.detail ?? "—"}</td>
                          <td className="whitespace-nowrap py-3 text-[#47617f]">
                            {fmtDateTime(a.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>
            <div className="space-y-6">
              <SectionCard title="System Health"
                subtitle="Live status reported by the API">
                {d.system_health ? (
                  <ul className="space-y-2.5">
                    <HealthRow label="Database" value={d.system_health.database} />
                    <HealthRow label="API" value={d.system_health.api} />
                    <li className="flex items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] px-4 py-3">
                      <span className="flex items-center gap-2 text-sm font-semibold text-[#0a2540]">
                        <Activity className="h-4.5 w-4.5 text-[#0077e6]" aria-hidden />
                        API uptime
                      </span>
                      <span className="text-sm font-bold text-[#0a2540]">
                        {fmtUptime(d.system_health.uptime_seconds)}
                      </span>
                    </li>
                  </ul>
                ) : (
                  <EmptyNote>System health was not reported by the API.</EmptyNote>
                )}
              </SectionCard>
              <NotificationsCard items={d.notifications.items}
                unread={d.notifications.unread} />
            </div>
          </div>

          <VerificationManager initialItems={d.verification_requests ?? []} />

          <SectionCard title="Platform Tools">
            <QuickLinks links={[
              { href: "/admin/content", label: "Content Management", icon: BookOpen, sub: "Courses and events" },
              { href: "/admin/reports", label: "Reports", icon: Flag, sub: "Moderation queue" },
              { href: "/admin/ai", label: "AI Console", icon: Cpu, sub: "Provider and usage" },
              { href: "/admin/audit-logs", label: "Audit Logs", icon: Activity, sub: "Admin action history" },
            ]} />
            <p className="mt-4 text-sm text-[#47617f]">
              Looking for someone specific?{" "}
              <Link href="/admin/users" className="font-semibold text-[#0077e6] hover:underline">
                Search all users
              </Link>{" "}
              or use the role management pages in the sidebar.
            </p>
          </SectionCard>
        </div>
      )}
    </DashboardState>
  );
}

export default function AdminPage() {
  return (
    <RoleShell role="ADMIN" title="Admin Dashboard"
      subtitle="Users, verification requests and system health.">
      <Inner />
    </RoleShell>
  );
}
