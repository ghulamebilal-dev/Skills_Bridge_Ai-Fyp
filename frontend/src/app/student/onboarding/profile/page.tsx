"use client";
import Link from "next/link";
import { RequireRole } from "@/lib/auth";
import { STUDENT_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { Stepper } from "@/components/blueprint";
const STEPS = ["Profile", "Preferences", "Readiness", "Assessment", "Results"];
export default function Page() {
  return (
    <RequireRole roles={["STUDENT"]}>
      <RoleShell role="STUDENT" title="Onboarding: Academic profile" subtitle="Institution, subjects and current goals. Save and resume any time." nav={STUDENT_NAV}>
        <SectionCard title="Academic profile">
          <Stepper steps={STEPS} current={0} />
          <p className="mt-4 text-sm text-[#475569]">
            Continue in the guided setup — your answers save as you go and you can
            resume later. We only ask for what personalises your recommendations.
          </p>
          <Link href="/signup/student?resume=1"
            className="mt-4 inline-block rounded-[10px] bg-[#2563EB] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1D4ED8]">
            Continue setup
          </Link>
        </SectionCard>
      </RoleShell>
    </RequireRole>
  );
}
