"use client";
import { RoleShell } from "@/components/role-shell";
import { LearningPathPage } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="My Learning Path"
      subtitle="Your step-by-step roadmap, milestones and weekly target.">
      <LearningPathPage />
    </RoleShell>
  );
}
