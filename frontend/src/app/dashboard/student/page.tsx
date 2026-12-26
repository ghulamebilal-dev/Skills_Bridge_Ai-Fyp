"use client";
/** Phase 02 student dashboard overview — real data from /phase02/dashboard. */
import Link from "next/link";
import {
  Award, BookOpen, Bot, CalendarCheck, CalendarClock, ClipboardCheck,
  FlaskConical, HeartHandshake, Route, User,
} from "lucide-react";
import { levelLabel } from "@/lib/api";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, RoleShell, SectionCard, StatCard,
} from "@/components/role-shell";
import { JourneyCards } from "@/components/phase03";
import { Phase04DashboardSection } from "@/components/phase04";
import { GamificationSummarySection } from "@/components/phase05";
import { StudentLmsSection } from "@/components/phase06";
import {
  ActivityList, DashboardState, LineChart, NotificationsCard,
  ProfileCompletionRing, QuickLinks, usePhase02Dashboard, WelcomeBanner,
} from "@/components/phase02";

function Inner() {
  const q = usePhase02Dashboard();
  return (
    <DashboardState q={q}>
      {(d) => (
        <div className="space-y-6">
          <WelcomeBanner name={d.full_name}
            tagline="Keep learning. Build skills. Achieve more.">
            <ProfileCompletionRing percent={d.profile_completion ?? 0} />
            <div>
              <p className="text-sm font-semibold text-[#0a2540]">
                Profile {Math.round(d.profile_completion ?? 0)}% complete
                {d.academic_level ? ` · ${levelLabel(d.academic_level)}` : ""}
              </p>
              <p className="mt-0.5 max-w-sm text-xs text-[#47617f]">
                A complete profile helps SkillBridge recommend the right
                teachers, courses and assessments for you.
              </p>
              <Link href="/student/profile" className={`${primaryLinkCls} mt-3`}>
                <User className="h-4 w-4" aria-hidden /> Update Profile
              </Link>
            </div>
          </WelcomeBanner>

          <JourneyCards name={d.full_name} />

          <Phase04DashboardSection />

          <StudentLmsSection />

          <GamificationSummarySection />

          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard label="My Courses" icon={BookOpen} href="/student/courses"
              value={String(d.counts?.courses ?? 0)} sub="Enrolled courses" />
            <StatCard label="My Assessments" icon={ClipboardCheck} href="/student/assessments"
              value={String(d.counts?.assessments ?? 0)} sub="Assessments taken / assigned" />
            <StatCard label="Achievements" icon={Award} href="/student/achievements"
              value={String(d.counts?.achievements ?? 0)} sub="Badges earned" />
          </div>

          <div className="grid items-start gap-6 xl:grid-cols-3">
            <SectionCard title="Learning Progress"
              subtitle="Your recent learning activity"
              className="xl:col-span-2"
              action={<Link href="/student/progress"
                className="text-sm font-semibold text-[#0077e6] hover:underline">
                View Progress</Link>}>
              <LineChart series={d.activity_series ?? []} label="learning progress" />
            </SectionCard>
            <NotificationsCard items={d.notifications.items}
              unread={d.notifications.unread} />
          </div>

          <div className="grid items-start gap-6 lg:grid-cols-2">
            <SectionCard title="Recent Activity" subtitle="Your latest actions on SkillBridge">
              <ActivityList items={d.recent_activity} />
            </SectionCard>
            <SectionCard title="Continue Exploring"
              subtitle="Tools and spaces beyond your courses">
              <QuickLinks links={[
                { href: "/student/learning-path", label: "Learning Path", icon: Route, sub: "Your guided roadmap" },
                { href: "/student/assistant", label: "AI Study Assistant", icon: Bot, sub: "Ask, practise, revise" },
                { href: "/student/research", label: "Research Workspace", icon: FlaskConical, sub: "Projects and mentors" },
                { href: "/student/events", label: "Events", icon: CalendarCheck, sub: "Workshops and sessions" },
                { href: "/student/bookings", label: "My Bookings", icon: CalendarClock, sub: "Trials and sessions" },
                { href: "/student/wellbeing", label: "Wellbeing", icon: HeartHandshake, sub: "Support and check-ins" },
              ]} />
              <div className="mt-4 flex flex-wrap gap-3">
                <Link href="/student/recommendations" className={primaryLinkCls}>
                  Find Teachers
                </Link>
                <Link href="/courses" className={outlineLinkCls}>Browse Courses</Link>
              </div>
              {(d.counts?.courses ?? 0) === 0 && (
                <div className="mt-4">
                  <EmptyNote>
                    You are not enrolled in any course yet. Browse the catalogue
                    or check your recommendations to get started.
                  </EmptyNote>
                </div>
              )}
            </SectionCard>
          </div>
        </div>
      )}
    </DashboardState>
  );
}

export default function StudentDashboardPage() {
  return (
    <RoleShell role="STUDENT" title="Student Dashboard"
      subtitle="Your learning, progress and achievements at a glance.">
      <Inner />
    </RoleShell>
  );
}
