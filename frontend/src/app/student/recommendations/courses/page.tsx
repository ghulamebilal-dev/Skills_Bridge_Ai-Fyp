"use client";
import { RoleShell } from "@/components/role-shell";
import { RecommendationListPage } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Recommended Courses"
      subtitle="Courses ranked against your skills, goals and budget.">
      <RecommendationListPage kind="courses" />
    </RoleShell>
  );
}
