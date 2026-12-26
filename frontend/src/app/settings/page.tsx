"use client";
/** Generic settings route: renders the shared Phase 02 settings inside the
 * signed-in user's role shell. */
import { RequireRole, useAuth } from "@/lib/auth";
import { RoleShell, type Role } from "@/components/role-shell";
import { SettingsInner } from "@/components/phase02";

export default function SettingsPage() {
  const { user, loading } = useAuth();
  if (loading || !user) {
    return (
      <RequireRole roles={["STUDENT", "TEACHER", "PSYCHOLOGIST", "RESEARCHER", "ADMIN"]}>
        <div />
      </RequireRole>
    );
  }
  return (
    <RoleShell role={user.role as Role} title="Settings"
      subtitle="Account information and password.">
      <SettingsInner role={user.role as Role} />
    </RoleShell>
  );
}
