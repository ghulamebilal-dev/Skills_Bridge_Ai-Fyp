"use client";
import { RoleShell } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="RESEARCHER" title="My Profile"
      subtitle="Your research profile, publications and mentorship details.">
      <ProfileForm role="RESEARCHER" />
    </RoleShell>
  );
}
