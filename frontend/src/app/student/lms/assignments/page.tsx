"use client";
import { RoleShell } from "@/components/role-shell";
import { StudentAssignments } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Assignments" subtitle="Submit work and see marks and feedback">
      <StudentAssignments />
    </RoleShell>
  );
}
