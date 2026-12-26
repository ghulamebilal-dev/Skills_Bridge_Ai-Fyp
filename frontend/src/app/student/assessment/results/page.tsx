"use client";
import { RoleShell } from "@/components/role-shell";
import { ResultsView } from "@/components/phase03";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Assessment Results"
      subtitle="Your score, skill level and category analysis.">
      <ResultsView />
    </RoleShell>
  );
}
