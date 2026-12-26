"use client";
import Link from "next/link";
import { CalendarClock } from "lucide-react";
import { outlineLinkCls, RoleShell, SectionCard } from "@/components/role-shell";
import { MentorshipRequests } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="RESEARCHER" title="Mentorship"
      subtitle="Student mentorship requests and your decisions.">
      <div className="space-y-6">
        <SectionCard title="Mentorship Requests"
          subtitle="Accept to start mentoring a student, or decline with the student notified either way.">
          <MentorshipRequests />
        </SectionCard>
        <SectionCard title="Mentorship availability"
          subtitle="Keep your weekly slots current so students know when you can meet.">
          <Link href="/researcher/availability" className={outlineLinkCls}>
            <CalendarClock className="h-4 w-4" aria-hidden /> Manage Availability
          </Link>
        </SectionCard>
      </div>
    </RoleShell>
  );
}
