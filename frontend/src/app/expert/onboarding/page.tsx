"use client";
import Link from "next/link";
import { RequireRole } from "@/lib/auth";
import { TEACHER_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { Stepper } from "@/components/blueprint";
export default function Page() {
  return (
    <RequireRole roles={["TEACHER"]}>
      <RoleShell role="TEACHER" title="Expert onboarding"
        subtitle="Professional profile, documents, teaching setup, services and pricing."
        nav={TEACHER_NAV}>
        <SectionCard title="Setup steps">
          <Stepper steps={["Account", "Professional profile", "Teaching setup", "Services & pricing", "Review"]} current={1} />
          <p className="mt-4 text-sm text-[#475569]">
            Teachers and mentors use the same guided setup — choose Mentor kind in
            your profile if you offer research mentorship. Your profile is verified
            by an admin before it becomes publicly bookable.
          </p>
          <Link href="/signup/teacher?resume=1"
            className="mt-4 inline-block rounded-[10px] bg-[#2563EB] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1D4ED8]">
            Continue setup
          </Link>
        </SectionCard>
      </RoleShell>
    </RequireRole>
  );
}
