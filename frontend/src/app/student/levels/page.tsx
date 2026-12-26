"use client";
/** Phase 05 levels: every level, its XP threshold and benefits,
 * with the current level highlighted. Target of "View Level Benefits". */
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Lock } from "lucide-react";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner } from "@/components/ui";
import { fmtXp, GamificationIcon, LevelShield, XpBar } from "@/components/phase05";
import { getLevels } from "@/lib/phase05";

function Inner() {
  const q = useQuery({ queryKey: ["phase05", "levels"],
    queryFn: getLevels, retry: 1 });

  if (q.isLoading) return <Spinner label="Loading levels…" />;
  if (q.isError || !q.data) {
    return <ErrorState
      message={(q.error as Error)?.message ?? "Could not load levels."}
      onRetry={() => void q.refetch()} />;
  }
  const { current, levels } = q.data;

  return (
    <div className="space-y-6">
      <Link href="/student/achievements"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to Achievements
      </Link>

      <SectionCard title="Your Level">
        <div className="flex flex-wrap items-center gap-5">
          <LevelShield level={current} />
          <div className="min-w-[240px] flex-1">
            <p className="text-2xl font-extrabold text-[#0a2540]">
              Level {current.level} · {current.name}</p>
            <p className="mt-0.5 text-sm text-[#5B7290]">
              {fmtXp(current.total_xp)} earned
              {current.next_level
                ? ` · ${current.xp_to_next_level} XP to Level ${current.next_level.level} (${current.next_level.name})`
                : " · highest level reached"}
            </p>
            <div className="mt-3 max-w-md">
              <XpBar percent={current.progress_percent}
                label="Progress to next level" />
            </div>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="All Levels & Benefits"
        subtitle="Thresholds are total XP. XP is never removed, so levels never go down.">
        {levels.length === 0 ? (
          <EmptyNote>No levels are configured yet.</EmptyNote>
        ) : (
          <ol className="space-y-3">
            {levels.map((l) => {
              const isCurrent = l.level === current.level;
              return (
                <li key={l.level}
                  className={`flex flex-wrap items-center gap-4 rounded-2xl border p-4 ${
                    isCurrent
                      ? "border-[#00c2ff] bg-gradient-to-r from-[#eff8ff] to-white shadow-[0_0_0_1px_rgba(0,194,255,0.4)]"
                      : l.reached
                        ? "border-[#bfe3ff] bg-white"
                        : "border-[#DCE8F7] bg-[#F8FBFF]"}`}>
                  <span className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl text-white ${
                    l.reached
                      ? "bg-gradient-to-br from-[#00c2ff] to-[#0077ff]"
                      : "bg-gradient-to-br from-slate-300 to-slate-400"}`}>
                    <GamificationIcon name={l.icon} className="h-7 w-7" />
                  </span>
                  <div className="min-w-[200px] flex-1">
                    <p className="font-bold text-[#0a2540]">
                      Level {l.level} · {l.name}
                      {isCurrent && (
                        <span className="ml-2 rounded-full bg-[#0077ff] px-2.5 py-0.5 text-[11px] font-bold text-white">
                          Current level</span>)}
                    </p>
                    <p className="mt-0.5 text-sm text-[#5B7290]">
                      {l.benefits ?? "Keep earning XP to unlock this level."}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-extrabold text-[#0a2540]">
                      {l.min_xp.toLocaleString("en-US")} XP</p>
                    <p className={`mt-0.5 inline-flex items-center gap-1 text-xs font-bold ${
                      l.reached ? "text-emerald-700" : "text-[#5B7290]"}`}>
                      {l.reached
                        ? <><CheckCircle2 className="h-3.5 w-3.5" aria-hidden /> Unlocked</>
                        : <><Lock className="h-3.5 w-3.5" aria-hidden />
                            {Math.max(0, l.min_xp - current.total_xp).toLocaleString("en-US")} XP to go</>}
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </SectionCard>
    </div>
  );
}

export default function LevelsPage() {
  return (
    <RoleShell role="STUDENT" title="Levels"
      subtitle="Level thresholds and the benefits each level unlocks.">
      <Inner />
    </RoleShell>
  );
}
