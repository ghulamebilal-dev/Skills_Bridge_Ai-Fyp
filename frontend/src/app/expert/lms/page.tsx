"use client";
import { RoleShell } from "@/components/role-shell";
import { TeacherCourseManagement } from "@/components/phase06-teacher";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Course Management" subtitle="Create, build and publish LMS courses">
      <TeacherCourseManagement />
    </RoleShell>
  );
}
