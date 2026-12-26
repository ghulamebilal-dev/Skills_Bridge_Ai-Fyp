"use client";
/** Phase 02 psychologist dashboard overview — real data from
 * /phase02/dashboard. Client context stays private; only session
 * scheduling details are shown here. */
import Link from "next/link";
import {
  BookOpen, CalendarCheck, CalendarClock, HeartHandshake, Star, User, Users,
} from "lucide-react";
import { fmtDateTime } from "@/lib/phase02";
import {
  EmptyNote, RoleShell, SectionCard, StatCard,
} from "@/components/role-shell";
import {
  ActivityList, DashboardState, NotificationsCard, QuickLinks,
  usePhase02Dashboard, VerificationBanner, WelcomeBanner,
} from "@/components/phase02";
import { StatusBadge } from "@/components/ui";

function Inner() {
  const q = usePhase02Dashboard();
  return (
    <DashboardState q={q}>
      {(d) => (
        <div className="space-y-6">
          <WelcomeBanner name={d.full_name}
            tagline="Support. Counsel. Empower." />

          <VerificationBanner status={d.verification_status}
            note={d.verification_note} profileHref="/psychologist/credentials"
            roleLabel="Psychologist" />

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Consultations" icon={CalendarCheck}
              href="/psychologist/appointments"
              value={String(d.counts?.sessions ?? 0)} sub="Total sessions" />
            <StatCard label="Clients" icon={Users} href="/psychologist/appointments"
              value={String(d.counts?.clients ?? 0)} sub="Students supported" />
            <StatCard label="Resources" icon={BookOpen} href="/psychologist/resources"
              value={String(d.counts?.resources ?? 0)} sub="Support resources" />
            <StatCard label="Rating" icon={Star}
              value={d.rating && d.rating.count > 0 ? d.rating.avg.toFixed(1) : "—"}
              sub={d.rating && d.rating.count > 0
                ? `From ${d.rating.count} review${d.rating.count === 1 ? "" : "s"}`
                : "No reviews yet"} />
          </div>

          <div className="grid items-start gap-6 xl:grid-cols-3">
            <SectionCard title="Upcoming Sessions"
              subtitle="Your next scheduled consultations"
              className="xl:col-span-2"
              action={<Link href="/psychologist/appointments"
                className="text-sm font-semibold text-[#0077e6] hover:underline">
                View All</Link>}>
              {(d.upcoming_sessions ?? []).length === 0 ? (
                <EmptyNote>
                  No upcoming sessions. When students book consultations in
                  your available slots, they will appear here.
                </EmptyNote>
              ) : (
                <ul className="space-y-3">
                  {(d.upcoming_sessions ?? []).map((s) => (
                    <li key={s.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
                      <span className="flex items-center gap-3">
                        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]">
                          <CalendarClock className="h-5 w-5" aria-hidden />
                        </span>
                        <span>
                          <span className="block font-bold text-[#0a2540]">
                            {s.client_name ?? "Student consultation"}
                          </span>
                          <span className="block text-sm text-[#47617f]">
                            {fmtDateTime(s.starts_at)}
                          </span>
                        </span>
                      </span>
                      <StatusBadge status={s.status} />
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
            <NotificationsCard items={d.notifications.items}
              unread={d.notifications.unread} />
          </div>

          <div className="grid items-start gap-6 lg:grid-cols-2">
            <SectionCard title="Quick Actions">
              <QuickLinks links={[
                { href: "/psychologist/availability", label: "Manage Availability", icon: CalendarClock, sub: "Weekly consultation slots" },
                { href: "/psychologist/resources", label: "View Resources", icon: BookOpen, sub: "Approved support resources" },
                { href: "/psychologist/profile", label: "Update Profile", icon: User, sub: "Bio, fee and languages" },
                { href: "/psychologist/support", label: "Student Support", icon: HeartHandshake, sub: "Shared support context" },
              ]} />
            </SectionCard>
            <SectionCard title="Recent Activity" subtitle="Your latest actions">
              <ActivityList items={d.recent_activity} />
            </SectionCard>
          </div>
        </div>
      )}
    </DashboardState>
  );
}

export default function PsychologistDashboardPage() {
  return (
    <RoleShell role="PSYCHOLOGIST" title="Psychologist Dashboard"
      subtitle="Consultations, availability, credentials and resources.">
      <Inner />
    </RoleShell>
  );
}
