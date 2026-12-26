"use client";
/** Phase 05 challenges: daily/weekly/one-off tabs, active progress,
 * completed & expired history, plus the study-session widget. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner } from "@/components/ui";
import {
  ChallengeCard, SegmentedControl, StudySessionWidget,
} from "@/components/phase05";
import { getChallenges } from "@/lib/phase05";

type Tab = "DAILY" | "WEEKLY" | "ONE_OFF" | "ALL";

function Inner() {
  const [tab, setTab] = useState<Tab>("DAILY");
  const q = useQuery({ queryKey: ["phase05", "challenges"],
    queryFn: getChallenges, retry: 1 });

  if (q.isLoading) return <Spinner label="Loading challenges…" />;
  if (q.isError || !q.data) {
    return <ErrorState
      message={(q.error as Error)?.message ?? "Could not load challenges."}
      onRetry={() => void q.refetch()} />;
  }
  const active = q.data.items.filter((c) =>
    tab === "ALL" ? true : c.period_type === tab);
  const history = q.data.history;

  return (
    <div className="space-y-6">
      <SectionCard title="Challenges"
        subtitle="Complete challenges to earn bonus XP. Progress updates from your real activity."
        action={
          <SegmentedControl label="Challenge period" value={tab}
            onChange={setTab}
            options={[{ value: "DAILY", label: "Daily" },
                      { value: "WEEKLY", label: "Weekly" },
                      { value: "ONE_OFF", label: "Special" },
                      { value: "ALL", label: "All" }]} />}>
        {active.length === 0 ? (
          <EmptyNote>
            No {tab === "ALL" ? "" : tab.toLowerCase().replace("_", "-")}{" "}
            challenges right now. New daily challenges arrive each day and
            weekly challenges each Monday.
          </EmptyNote>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {active.map((c) => <ChallengeCard key={c.id} challenge={c} />)}
          </div>
        )}
      </SectionCard>

      <SectionCard title="Study Session"
        subtitle="Study minutes and sessions count toward several challenges">
        <StudySessionWidget />
      </SectionCard>

      <SectionCard title="Completed & Past Challenges"
        subtitle="Your recent challenge history">
        {history.length === 0 ? (
          <EmptyNote>
            No completed or expired challenges yet. Finish one above and it
            will appear here with the XP you earned.
          </EmptyNote>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {history.map((c) => <ChallengeCard key={c.id} challenge={c} />)}
          </div>
        )}
      </SectionCard>
    </div>
  );
}

export default function ChallengesPage() {
  return (
    <RoleShell role="STUDENT" title="Challenges"
      subtitle="Daily and weekly goals that earn bonus XP.">
      <Inner />
    </RoleShell>
  );
}
