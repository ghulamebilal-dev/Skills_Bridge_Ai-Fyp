"use client";
/** Generic profile route: renders the Phase 02 per-role profile form inside
 * the signed-in user's role shell. */
import { RequireRole, useAuth } from "@/lib/auth";
import { RoleShell, type Role } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";

export default function ProfilePage() {
  const { user, loading } = useAuth();
  if (loading || !user) {
    return (
      <RequireRole roles={["STUDENT", "TEACHER", "PSYCHOLOGIST", "RESEARCHER", "ADMIN"]}>
        <div />
      </RequireRole>
    );
  }
  return (
    <RoleShell role={user.role as Role} title="My Profile"
      subtitle="Your photo and profile details.">
      <ProfileForm role={user.role as Role} />
    </RoleShell>
  );
}
