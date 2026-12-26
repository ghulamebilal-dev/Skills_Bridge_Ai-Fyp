"use client";
import { Suspense } from "react";
import { use } from "react";
import { RoleShell } from "@/components/role-shell";
import { CoursePlayer } from "@/components/phase06-student";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RoleShell role="STUDENT" title="Course Player">
      <Suspense><CoursePlayer courseId={id} /></Suspense>
    </RoleShell>
  );
}
