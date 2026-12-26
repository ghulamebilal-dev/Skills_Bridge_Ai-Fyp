"use client";
import { RoleShell } from "@/components/role-shell";
import { AdminLms } from "@/components/phase06-admin";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="LMS Management"
      subtitle="Course review, categories, reported content and certificates">
      <AdminLms />
    </RoleShell>
  );
}
