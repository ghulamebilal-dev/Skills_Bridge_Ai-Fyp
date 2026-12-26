"use client";
import { RoleShell } from "@/components/role-shell";
import { SettingsInner } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Settings"
      subtitle="Account information and password.">
      <SettingsInner role="TEACHER" />
    </RoleShell>
  );
}
