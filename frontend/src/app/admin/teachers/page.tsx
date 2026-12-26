"use client";
import { RoleShell } from "@/components/role-shell";
import { AdminUsersManager } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="Teacher Management"
      subtitle="Teacher / expert accounts: search, view profiles, suspend or activate.">
      <AdminUsersManager presetRole="TEACHER" title="Teachers" />
    </RoleShell>
  );
}
