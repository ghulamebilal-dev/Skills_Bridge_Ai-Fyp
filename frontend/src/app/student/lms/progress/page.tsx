"use client";
import { RoleShell } from "@/components/role-shell";
import { StudentProgress } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Progress & Attendance" subtitle="Course progress, learning hours and attendance">
      <StudentProgress />
    </RoleShell>
  );
}
