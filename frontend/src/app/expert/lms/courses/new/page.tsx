"use client";
import { RoleShell } from "@/components/role-shell";
import { CreateCourse } from "@/components/phase06-teacher";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Create Course" subtitle="Start a new LMS course draft">
      <CreateCourse />
    </RoleShell>
  );
}
