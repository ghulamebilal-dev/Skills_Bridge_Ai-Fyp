"use client";
import Link from "next/link";
import { RequireRole } from "@/lib/auth";
import { STUDENT_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { Stepper } from "@/components/blueprint";
const STEPS = ["Profile", "Preferences", "Readiness", "Assessment", "Results"];
export default function Page() {
  return (
    <RequireRole roles={["STUDENT"]}>
      <RoleShell role="STUDENT" title="Onboarding: Preferences" subtitle="Goal, interest, budget (PKR), mode, weekly availability and Research Mode." nav={STUDENT_NAV}>
        <SectionCard title="Preferences">
          <Stepper steps={STEPS} current={1} />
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
