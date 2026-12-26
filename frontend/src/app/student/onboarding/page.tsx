"use client";
import { RoleShell } from "@/components/role-shell";
import { OnboardingWizard } from "@/components/phase03";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Student Onboarding"
      subtitle="Academic background, technical skills and learning interests.">
      <OnboardingWizard />
    </RoleShell>
  );
}
