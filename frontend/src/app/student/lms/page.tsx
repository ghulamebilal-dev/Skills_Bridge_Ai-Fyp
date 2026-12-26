"use client";
import { RoleShell } from "@/components/role-shell";
import { LmsHome } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Learning Home" subtitle="Continue courses, live classes, assignments and certificates">
      <LmsHome />
    </RoleShell>
  );
}
