"use client";
/** Admin user management: search, role filter, view, suspend/activate. */
import { RoleShell } from "@/components/role-shell";
import { AdminUsersManager } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="User Management"
      subtitle="All accounts across students, teachers, researchers, psychologists and admins.">
      <AdminUsersManager title="Users" />
    </RoleShell>
  );
}
