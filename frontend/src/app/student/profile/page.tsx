"use client";
import { RoleShell } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="My Profile"
      subtitle="Your photo, academic level, institution, goals and interests.">
      <ProfileForm role="STUDENT" />
    </RoleShell>
  );
}
