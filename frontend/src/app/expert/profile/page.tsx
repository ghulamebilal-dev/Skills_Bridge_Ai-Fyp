"use client";
import Link from "next/link";
import { CalendarClock } from "lucide-react";
import { outlineLinkCls, RoleShell, SectionCard } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="My Profile"
      subtitle="Headline, qualifications, expertise, hourly price and teaching mode.">
      <div className="space-y-6">
        <ProfileForm role="TEACHER" />
        <SectionCard title="Availability"
          subtitle="Students book trials and sessions inside your weekly slots.">
          <Link href="/expert/availability" className={outlineLinkCls}>
            <CalendarClock className="h-4 w-4" aria-hidden /> Manage Availability
          </Link>
        </SectionCard>
      </div>
    </RoleShell>
  );
}
