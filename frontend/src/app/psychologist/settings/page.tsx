"use client";
import { RoleShell } from "@/components/role-shell";
import { SettingsInner } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="PSYCHOLOGIST" title="Settings"
      subtitle="Account information and password.">
      <SettingsInner role="PSYCHOLOGIST" />
    </RoleShell>
  );
}
