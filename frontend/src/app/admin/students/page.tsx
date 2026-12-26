"use client";
import { RoleShell } from "@/components/role-shell";
import { AdminUsersManager } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="Student Management"
      subtitle="Student accounts: search, view profiles, suspend or activate.">
      <AdminUsersManager presetRole="STUDENT" title="Students" />
    </RoleShell>
  );
}
