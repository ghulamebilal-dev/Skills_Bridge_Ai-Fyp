"use client";
import { RoleShell } from "@/components/role-shell";
import { RecommendationsOverview } from "@/components/phase04";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Recommendations"
      subtitle="Personalized teachers, courses, mentors and resources matched to your profile.">
      <RecommendationsOverview />
    </RoleShell>
  );
}
