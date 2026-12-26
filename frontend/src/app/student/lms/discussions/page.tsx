"use client";
import { Suspense } from "react";
import { RoleShell } from "@/components/role-shell";
import { StudentDiscussions } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Discussions" subtitle="Course discussion boards">
      <Suspense><StudentDiscussions /></Suspense>
    </RoleShell>
  );
}
