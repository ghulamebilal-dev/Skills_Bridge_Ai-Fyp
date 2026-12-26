"use client";
import { RoleShell } from "@/components/role-shell";
import { AdminUsersManager } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="Mentor Management"
      subtitle="Researcher / mentor accounts: search, view profiles, suspend or activate.">
      <AdminUsersManager presetRole="RESEARCHER" title="Mentors" />
    </RoleShell>
  );
}
