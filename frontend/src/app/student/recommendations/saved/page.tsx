"use client";
import { RoleShell } from "@/components/role-shell";
import { SavedPage } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Saved Items"
      subtitle="Teachers, courses, mentors and resources you saved for later.">
      <SavedPage />
    </RoleShell>
  );
}
