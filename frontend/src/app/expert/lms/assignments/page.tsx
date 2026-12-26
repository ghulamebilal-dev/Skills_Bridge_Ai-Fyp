"use client";
import { RoleShell } from "@/components/role-shell";
import { TeacherAssignments } from "@/components/phase06-teacher";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Assignments" subtitle="Create assignments and evaluate submissions">
      <TeacherAssignments />
    </RoleShell>
  );
}
