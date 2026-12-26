"use client";
import { RoleShell } from "@/components/role-shell";
import { RecommendationListPage } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Recommended Resources"
      subtitle="Learning resources matched to your level and focus areas.">
      <RecommendationListPage kind="resources" />
    </RoleShell>
  );
}
