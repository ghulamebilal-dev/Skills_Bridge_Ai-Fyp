"use client";
/** Phase 05 all badges: earned/locked with progress, category filter tabs. */
import Link from "next/link";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner } from "@/components/ui";
import { BadgeTile, SegmentedControl, XpBar } from "@/components/phase05";
import { categoryLabel, getBadges } from "@/lib/phase05";

function Inner() {
  const [category, setCategory] = useState<string>("all");
  const q = useQuery({ queryKey: ["phase05", "badges"],
    queryFn: getBadges, retry: 1 });
  const categories = useMemo(() => {
    const set = new Set((q.data?.items ?? []).map((b) => b.category));
    return [...set].sort();
  }, [q.data]);

  if (q.isLoading) return <Spinner label="Loading badges…" />;
  if (q.isError || !q.data) {
    return <ErrorState
      message={(q.error as Error)?.message ?? "Could not load badges."}
      onRetry={() => void q.refetch()} />;
  }
  const items = category === "all"
    ? q.data.items : q.data.items.filter((b) => b.category === category);
  const earned = items.filter((b) => b.earned);
  const locked = items.filter((b) => !b.earned);

  return (
    <div className="space-y-6">
      <Link href="/student/achievements"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to Achievements
      </Link>
      <SectionCard title="All Badges"
        subtitle={`${q.data.earned} of ${q.data.total} badges earned`}>
        <div className="max-w-md">
          <XpBar percent={q.data.total ? 100 * q.data.earned / q.data.total : 0}
            label="Badge collection" />
        </div>
        <div className="mt-5 overflow-x-auto pb-1">
          <SegmentedControl label="Badge category" value={category}
            onChange={setCategory}
            options={[{ value: "all", label: "All" },
              ...categories.map((c) => ({ value: c, label: categoryLabel(c) }))]} />
        </div>
      </SectionCard>

      <SectionCard title={`Earned (${earned.length})`}>
        {earned.length === 0 ? (
          <EmptyNote>
            No badges earned in this category yet. Locked badges below show
            exactly how close you are.
          </EmptyNote>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {earned.map((b) => <BadgeTile key={b.id} badge={b} />)}
          </div>
        )}
      </SectionCard>

      <SectionCard title={`Locked (${locked.length})`}
        subtitle="Progress is measured from your real learning activity">
        {locked.length === 0 ? (
          <EmptyNote>Every badge in this category is earned. Outstanding.</EmptyNote>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {locked.map((b) => <BadgeTile key={b.id} badge={b} />)}
          </div>
        )}
      </SectionCard>
    </div>
  );
}

export default function BadgesPage() {
  return (
    <RoleShell role="STUDENT" title="Badges"
      subtitle="Every badge, earned and locked, with your progress.">
      <Inner />
    </RoleShell>
  );
}
