"use client";
import { RoleShell } from "@/components/role-shell";
import { MyCourses } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="My Courses" subtitle="Your enrolled courses and progress">
      <MyCourses />
    </RoleShell>
  );
}
