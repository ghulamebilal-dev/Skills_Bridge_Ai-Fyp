"use client";
import { RoleShell } from "@/components/role-shell";
import { SettingsInner } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Settings"
      subtitle="Account information and password.">
      <SettingsInner role="STUDENT" />
    </RoleShell>
  );
}
