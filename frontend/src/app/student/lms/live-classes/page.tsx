"use client";
import { RoleShell } from "@/components/role-shell";
import { StudentLiveClasses } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Live Classes" subtitle="Join external meeting links for your courses">
      <StudentLiveClasses />
    </RoleShell>
  );
}
