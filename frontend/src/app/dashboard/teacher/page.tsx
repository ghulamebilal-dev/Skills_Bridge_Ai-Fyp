"use client";
/** Phase 02 teacher dashboard overview — real data from /phase02/dashboard.
 * Earnings are sandbox-labelled; no real money moves in this phase. */
import Link from "next/link";
import {
  BarChart3, BookOpen, CalendarCheck, FlaskConical, PlusCircle, ScrollText,
  Star, Users, Video, Wallet,
} from "lucide-react";
import { pkr } from "@/lib/api";
import {
  outlineLinkCls, primaryLinkCls, RoleShell, SectionCard, StatCard,
} from "@/components/role-shell";
import {
  ActivityList, BarChart, DashboardState, NotificationsCard, QuickLinks,
  usePhase02Dashboard, VerificationBanner, WelcomeBanner,
} from "@/components/phase02";
import { TeacherLmsSection } from "@/components/phase06";

function Inner() {
  const q = usePhase02Dashboard();
  return (
    <DashboardState q={q}>
      {(d) => (
        <div className="space-y-6">
          <WelcomeBanner name={d.full_name}
            tagline="Share knowledge. Inspire students.">
            <Link href="/expert/courses/create" className={primaryLinkCls}>
              <PlusCircle className="h-4 w-4" aria-hidden /> Create Course
            </Link>
            <Link href="/expert/profile" className={outlineLinkCls}>My Profile</Link>
          </WelcomeBanner>

          <TeacherLmsSection />

          <VerificationBanner status={d.verification_status}
            note={d.verification_note} profileHref="/expert/profile"
            roleLabel="Teacher" />

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="My Courses" icon={BookOpen} href="/expert/courses"
              value={String(d.counts?.courses ?? 0)} sub="Course listings" />
            <StatCard label="Students" icon={Users} href="/expert/students"
              value={String(d.counts?.students ?? 0)} sub="Linked students" />
            <StatCard label="Earnings (sandbox)" icon={Wallet} href="/expert/earnings"
              value={pkr(d.earnings?.total_pkr ?? 0)}
              sub="Sandbox only — no real payouts yet" />
            <StatCard label="Rating" icon={Star}
              value={d.rating && d.rating.count > 0 ? d.rating.avg.toFixed(1) : "—"}
              sub={d.rating && d.rating.count > 0
                ? `From ${d.rating.count} review${d.rating.count === 1 ? "" : "s"}`
                : "No reviews yet"} />
          </div>

          <div className="grid items-start gap-6 xl:grid-cols-3">
            <SectionCard title="Earnings Overview (sandbox)"
              subtitle="Sandbox earnings over time. Test-mode figures only — live payments arrive in a later phase."
              className="xl:col-span-2">
              <BarChart series={d.earnings?.series ?? []} label="sandbox earnings"
                format={(v) => pkr(v)} />
            </SectionCard>
            <NotificationsCard items={d.notifications.items}
              unread={d.notifications.unread} />
          </div>

          <div className="grid items-start gap-6 lg:grid-cols-2">
            <SectionCard title="Recent Activity" subtitle="Your latest teaching activity">
              <ActivityList items={d.recent_activity} />
            </SectionCard>
            <section aria-label="Create more impact"
              className="sb-navy-bg rounded-3xl p-6 text-white shadow-[0_18px_40px_rgba(2,11,46,0.35)]">
              <h2 className="text-xl font-extrabold">Create More Impact</h2>
              <p className="mt-2 max-w-md text-sm text-blue-100/90">
                Publish a new course, add modules and lessons, and reach more
                students across Pakistan. New listings go through a quick
                admin review before they appear publicly.
              </p>
              <div className="mt-5 flex flex-wrap gap-3">
                <Link href="/expert/courses/create" className={primaryLinkCls}>
                  <PlusCircle className="h-4 w-4" aria-hidden /> Create Course
                </Link>
                <Link href="/expert/availability"
                  className="inline-flex items-center justify-center gap-2 rounded-full border-[1.5px] border-cyan-300/60 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/10">
                  Manage Availability
                </Link>
              </div>
            </section>
          </div>

          <SectionCard title="Teaching Tools" subtitle="Everything else from your workspace">
            <QuickLinks links={[
              { href: "/expert/events", label: "Events", icon: CalendarCheck, sub: "Workshops you host" },
              { href: "/expert/materials", label: "Materials", icon: ScrollText, sub: "Course resources" },
              { href: "/expert/classroom", label: "Classroom", icon: Video, sub: "Live sessions" },
              { href: "/expert/bookings", label: "Bookings", icon: CalendarCheck, sub: "Trials and sessions" },
              { href: "/expert/mentorship", label: "Mentorship", icon: FlaskConical, sub: "Research mentoring" },
              { href: "/expert/analytics", label: "Analytics", icon: BarChart3, sub: "Performance insights" },
            ]} />
          </SectionCard>
        </div>
      )}
    </DashboardState>
  );
}

export default function TeacherDashboardPage() {
  return (
    <RoleShell role="TEACHER" title="Teacher Dashboard"
      subtitle="Your courses, students and sandbox earnings at a glance.">
      <Inner />
    </RoleShell>
  );
}
