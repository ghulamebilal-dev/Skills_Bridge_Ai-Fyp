"use client";
import { use } from "react";
import { RoleShell } from "@/components/role-shell";
import { ManageCourse } from "@/components/phase06-teacher";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RoleShell role="TEACHER" title="Manage Course">
      <ManageCourse courseId={id} />
    </RoleShell>
  );
}
