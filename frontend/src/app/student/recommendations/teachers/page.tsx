"use client";
import { RoleShell } from "@/components/role-shell";
import { TeachersPage } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Recommended Teachers"
      subtitle="Compare teachers by expertise, price, rating and availability.">
      <TeachersPage />
    </RoleShell>
  );
}
