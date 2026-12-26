"use client";
import { RoleShell } from "@/components/role-shell";
import { AssessmentRunner } from "@/components/phase03";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Adaptive Skill Assessment"
      subtitle="Questions adapt to your answers across 10 Computer Science categories.">
      <AssessmentRunner />
    </RoleShell>
  );
}
