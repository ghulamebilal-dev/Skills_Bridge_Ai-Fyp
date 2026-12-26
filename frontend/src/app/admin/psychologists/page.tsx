"use client";
import { RoleShell } from "@/components/role-shell";
import { AdminUsersManager } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="Psychologist Management"
      subtitle="Psychologist accounts: search, view profiles, suspend or activate.">
      <AdminUsersManager presetRole="PSYCHOLOGIST" title="Psychologists" />
    </RoleShell>
  );
}
