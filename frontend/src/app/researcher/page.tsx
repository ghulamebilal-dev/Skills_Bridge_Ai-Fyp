"use client";
/** Phase 02 researcher / mentor dashboard — /phase02/dashboard aggregate
 * plus live mentorship requests from the existing researcher API. */
import Link from "next/link";
import {
  Atom, BookOpen, CalendarCheck, FileText, FolderOpen, Users,
} from "lucide-react";
import {
  EmptyNote, outlineLinkCls, RoleShell, SectionCard, StatCard,
} from "@/components/role-shell";
import {
  ActivityList, DashboardState, LineChart, MentorshipRequests,
  NotificationsCard, usePhase02Dashboard, VerificationBanner, WelcomeBanner,
} from "@/components/phase02";

function Inner() {
  const q = usePhase02Dashboard();
  return (
    <DashboardState q={q}>
      {(d) => (
        <div className="space-y-6">
          <WelcomeBanner name={d.full_name}
            tagline="Research. Mentor. Guide.">
            <Link href="/researcher/mentorship" className={outlineLinkCls}>
              <Users className="h-4 w-4" aria-hidden /> Mentorship Requests
            </Link>
            <Link href="/researcher/profile" className={outlineLinkCls}>My Profile</Link>
          </WelcomeBanner>

          <VerificationBanner status={d.verification_status}
            note={d.verification_note} profileHref="/researcher/profile"
            roleLabel="Mentor" />

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Research Papers" icon={FileText} href="/researcher/resources"
              value={String(d.counts?.papers ?? 0)} sub="Papers / projects" />
            <StatCard label="Mentorship Requests" icon={Users} href="/researcher/mentorship"
              value={String(d.counts?.requests ?? 0)} sub="Student requests" />
            <StatCard label="Research Resources" icon={FolderOpen} href="/researcher/resources"
              value={String(d.counts?.resources ?? 0)} sub="Shared resources" />
            <StatCard label="Mentorship Sessions" icon={CalendarCheck} href="/researcher/mentorship"
              value={String(d.counts?.sessions ?? 0)} sub="Sessions held / booked" />
          </div>

          <div className="grid items-start gap-6 xl:grid-cols-3">
            <SectionCard title="Mentorship Activity"
              subtitle="Your recent mentorship activity"
              className="xl:col-span-2">
              <LineChart series={d.activity_series ?? []} label="mentorship activity" />
            </SectionCard>
            <NotificationsCard items={d.notifications.items}
              unread={d.notifications.unread} />
          </div>

          <div className="grid items-start gap-6 lg:grid-cols-2">
            <SectionCard title="Research Interests"
              subtitle="Topics students see when they discover your profile"
              action={<Link href="/researcher/interests"
                className="text-sm font-semibold text-[#0077e6] hover:underline">
                Edit</Link>}>
              {(d.research_interests ?? []).length > 0 ? (
                <ul className="flex flex-wrap gap-2">
                  {(d.research_interests ?? []).map((interest) => (
                    <li key={interest}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#eff6ff] px-3.5 py-1.5 text-sm font-semibold text-[#062a6e]">
                      <Atom className="h-4 w-4 text-[#0077e6]" aria-hidden /> {interest}
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyNote>
                  No research interests yet — add them so students can find you
                  by topic.
                </EmptyNote>
              )}
              <div className="mt-4 flex flex-wrap gap-3">
                <Link href="/researcher/resources" className={outlineLinkCls}>
                  <BookOpen className="h-4 w-4" aria-hidden /> Research Resources
                </Link>
                <Link href="/researcher/availability" className={outlineLinkCls}>
                  Manage Availability
                </Link>
              </div>
            </SectionCard>
            <SectionCard title="Recent Activity" subtitle="Your latest actions">
              <ActivityList items={d.recent_activity} />
            </SectionCard>
          </div>

          <SectionCard title="Mentorship Requests"
            subtitle="Students requesting your guidance. Accept to start mentoring, or decline."
            action={<Link href="/researcher/mentorship"
              className="text-sm font-semibold text-[#0077e6] hover:underline">
              View All</Link>}>
            <MentorshipRequests />
          </SectionCard>
        </div>
      )}
    </DashboardState>
  );
}

export default function ResearcherDashboardPage() {
  return (
    <RoleShell role="RESEARCHER" title="Researcher / Mentor Dashboard"
      subtitle="Mentorship requests, research interests, resources and your profile.">
      <Inner />
    </RoleShell>
  );
}
