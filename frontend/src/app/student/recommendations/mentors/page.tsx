"use client";
import { RoleShell } from "@/components/role-shell";
import { RecommendationListPage } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Recommended Mentors"
      subtitle="Research mentors matched to your interests — express interest to connect.">
      <RecommendationListPage kind="mentors" />
    </RoleShell>
  );
}
