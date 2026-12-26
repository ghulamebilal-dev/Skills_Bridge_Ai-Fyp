"use client";
import { use } from "react";
import { RoleShell } from "@/components/role-shell";
import { CourseDetail } from "@/components/phase06-student";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RoleShell role="STUDENT" title="Course">
      <CourseDetail courseId={id} />
    </RoleShell>
  );
}
