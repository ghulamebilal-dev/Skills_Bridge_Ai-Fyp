"use client";
import { RoleShell } from "@/components/role-shell";
import { PreferencesWizard } from "@/components/phase03";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Learning Goals & Preferences"
      subtitle="Goals, budget, learning mode, availability and research interest.">
      <PreferencesWizard />
    </RoleShell>
  );
}
