"use client";
import Link from "next/link";
import { RequireRole } from "@/lib/auth";
import { PSYCHOLOGIST_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { Stepper } from "@/components/blueprint";
export default function Page() {
  return (
    <RequireRole roles={["PSYCHOLOGIST"]}>
      <RoleShell role="PSYCHOLOGIST" title="Psychologist onboarding"
        subtitle="Credentials and licence, documents, practice profile and availability."
        nav={PSYCHOLOGIST_NAV}>
        <SectionCard title="Setup steps">
          <Stepper steps={["Account", "Credentials", "Practice profile", "Review"]} current={1} />
          <p className="mt-4 text-sm text-[#475569]">
            Your credentials are verified by an admin before students can book you.
            Student wellbeing data is never shared with teachers.
          </p>
          <Link href="/signup/psychologist?resume=1"
            className="mt-4 inline-block rounded-[10px] bg-[#2563EB] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1D4ED8]">
            Continue setup
          </Link>
        </SectionCard>
      </RoleShell>
    </RequireRole>
  );
}
