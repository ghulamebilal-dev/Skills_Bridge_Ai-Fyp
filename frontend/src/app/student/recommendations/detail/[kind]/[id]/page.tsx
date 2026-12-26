import { RoleShell } from "@/components/role-shell";
import { RecommendationDetail } from "@/components/phase04";

export default async function Page({ params }: {
  params: Promise<{ kind: string; id: string }>;
}) {
  const { kind, id } = await params;
  return (
    <RoleShell role="STUDENT" title="Recommendation Details"
      subtitle="Why this matches you, and how the score was calculated.">
      <RecommendationDetail kind={kind} id={decodeURIComponent(id)} />
    </RoleShell>
  );
}
