"use client";
import { RoleShell } from "@/components/role-shell";
import { TeacherLiveClasses } from "@/components/phase06-teacher";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Live Classes" subtitle="Schedule classes and mark attendance">
      <TeacherLiveClasses />
    </RoleShell>
  );
}
