"use client";
import { RoleShell } from "@/components/role-shell";
import { Catalog } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Explore Courses" subtitle="Published courses from verified teachers">
      <Catalog />
    </RoleShell>
  );
}
