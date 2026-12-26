"use client";
/** Phase 05 gamification dashboard: level, XP, streak, achievements,
 * challenges, leaderboard preview, learning path and rewards analytics —
 * all real data from /phase05/dashboard (+ leaderboard preview fetch). */
import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Award, BarChart3, Flame, Gift, History, Layers, Route, Sparkles,
  Target, Trophy, TrendingUp,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { EmptyNote, outlineLinkCls, primaryLinkCls, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner } from "@/components/ui";
import {
  ActivityLineChart, BadgeHexagon, CelebrationWatcher, ChallengeCard,
  DonutChart, fmtXp, GamificationIcon, LeaderboardTable, LevelShield,
  SegmentedControl, StreakCard, StudySessionWidget, XpBar,
} from "@/components/phase05";
import {
  getGamificationDashboard, getLeaderboard, type LeaderboardWindow,
} from "@/lib/phase05";

type AnalyticsRange = "7d" | "30d" | "all";

function Inner() {
  const { user } = useAuth();
  const [boardWindow, setBoardWindow] = useState<LeaderboardWindow>("weekly");
  const [range, setRange] = useState<AnalyticsRange>("7d");
  const q = useQuery({ queryKey: ["phase05", "dashboard"],
    queryFn: getGamificationDashboard, retry: 1 });
  const board = useQuery({
    queryKey: ["phase05", "leaderboard", "preview", boardWindow],
    queryFn: () => getLeaderboard(boardWindow, { pageSize: 5 }), retry: 1 });

  if (q.isLoading) return <Spinner label="Loading your achievements…" />;
  if (q.isError || !q.data) {
    return <ErrorState
      message={(q.error as Error)?.message ?? "Could not load achievements."}
      onRetry={() => void q.refetch()} />;
  }
  const d = q.data;
  const firstName = user?.full_name?.split(" ")[0] ?? "Learner";

  return (
    <div className="space-y-6">
      <CelebrationWatcher dashboard={d} />

      {/* Welcome banner */}
      <section className="sb-navy-bg relative overflow-hidden rounded-3xl px-6 py-7 text-white shadow-[0_18px_44px_rgba(4,42,110,0.35)] sm:px-8">
        <Trophy aria-hidden className="pointer-events-none absolute -right-6 -top-6 h-44 w-44 text-cyan-400/15" />
        <p className="text-xs font-bold uppercase tracking-widest text-[#38BDF8]">
          Achievements</p>
        <h2 className="mt-1 text-2xl font-extrabold sm:text-3xl">
          Welcome back, {firstName}</h2>
        <p className="mt-1 max-w-xl text-sm text-blue-100/85">
          Learn more, achieve more. Earn XP from lessons, assessments,
          milestones and challenges — breaks never take XP away.
        </p>
        {(d.equipped.title || d.equipped.frame) && (
          <p className="mt-3 flex flex-wrap gap-2 text-xs font-bold">
            {d.equipped.title && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 ring-1 ring-cyan-400/40">
                <GamificationIcon name={d.equipped.title.icon} className="h-3.5 w-3.5 text-[#00c2ff]" />
                {d.equipped.title.name}</span>)}
            {d.equipped.frame && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 ring-1 ring-cyan-400/40">
                <GamificationIcon name={d.equipped.frame.icon} className="h-3.5 w-3.5 text-[#00c2ff]" />
                {d.equipped.frame.name}</span>)}
          </p>
        )}
      </section>

      {/* Level / total XP / streak */}
      <div className="grid items-stretch gap-5 lg:grid-cols-3">
        <SectionCard title="Your Level" className="h-full">
          <div className="flex items-center gap-5">
            <LevelShield level={d.level} />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-[#5B7290]">
                Level {d.level.level}</p>
              <p className="truncate text-2xl font-extrabold text-[#0a2540]">
                {d.level.name}</p>
              <div className="mt-3">
                <XpBar percent={d.level.progress_percent}
                  label={d.level.next_level
                    ? `${d.level.xp_to_next_level} XP to Level ${d.level.next_level.level} (${d.level.next_level.name})`
                    : "Highest level reached"}
                  rightLabel={d.level.next_level_xp
                    ? `${d.total_xp.toLocaleString("en-US")} / ${d.level.next_level_xp.toLocaleString("en-US")} XP`
                    : fmtXp(d.total_xp)} />
              </div>
              <Link href="/student/levels" className={`${outlineLinkCls} mt-4 !px-4 !py-2 text-xs`}>
                <Layers className="h-4 w-4" aria-hidden /> View Level Benefits
              </Link>
            </div>
          </div>
        </SectionCard>

        <SectionCard title="Total XP" className="h-full">
          <div className="flex items-center gap-4">
            <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#00c2ff] to-[#0077ff] text-white shadow-[0_10px_24px_rgba(0,144,255,0.45)]">
              <Sparkles className="h-8 w-8" aria-hidden />
            </span>
            <div>
              <p className="text-3xl font-extrabold leading-tight text-[#0a2540]">
                {d.total_xp.toLocaleString("en-US")}</p>
              <p className="text-sm font-semibold text-emerald-600">
                +{d.week_xp.toLocaleString("en-US")} XP this week</p>
            </div>
          </div>
          <p className="mt-4 text-sm text-[#5B7290]">
            XP comes only from real learning activity and is never removed.
          </p>
          <Link href="/student/xp-history"
            className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
            <History className="h-4 w-4" aria-hidden /> View XP history
          </Link>
        </SectionCard>

        <SectionCard title="Learning Streak" className="h-full">
          <StreakCard streak={d.streak} dailyGoal={d.daily_goal} />
        </SectionCard>
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-5">
        <div className="min-w-0 space-y-5 xl:col-span-3">
          {/* Achievements */}
          <SectionCard title="Your Achievements"
            subtitle={`${d.badges_earned} of ${d.badges_total} badges earned`}
            action={<Link href="/student/achievements/badges"
              className="text-sm font-semibold text-[#0077e6] hover:underline">
              View All</Link>}>
            {d.badges_recent.length === 0 ? (
              <EmptyNote>
                No badges earned yet. Complete a lesson, assessment or daily
                goal to earn your first badge — locked badges and their
                progress are on the badges page.
              </EmptyNote>
            ) : (
              <ul className="flex flex-wrap gap-4">
                {d.badges_recent.map((b) => (
                  <li key={b.id} className="flex w-24 flex-col items-center text-center">
                    <BadgeHexagon icon={b.icon} category={b.category}
                      earned={b.earned} name={b.name} size={72} />
                    <span className="mt-2 line-clamp-2 text-xs font-bold text-[#0a2540]">
                      {b.name}</span>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          {/* Learning path summary */}
          <SectionCard title="Personalized Learning Path"
            action={<Link href="/student/learning-path"
              className="text-sm font-semibold text-[#0077e6] hover:underline">
              Open Learning Path</Link>}>
            {d.learning_path ? (
              <div className="flex flex-wrap items-center gap-5">
                <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-500 to-indigo-700 text-white">
                  <Route className="h-7 w-7" aria-hidden />
                </span>
                <div className="min-w-[220px] flex-1">
                  <p className="font-bold text-[#0a2540]">{d.learning_path.goal}</p>
                  <div className="mt-2">
                    <XpBar percent={d.learning_path.percent}
                      label={`${d.learning_path.milestones_completed} of ${d.learning_path.milestones_total} milestones completed`} />
                  </div>
                </div>
              </div>
            ) : (
              <EmptyNote>
                No active learning path yet. Generate one from your assessment
                results to earn milestone XP.
              </EmptyNote>
            )}
          </SectionCard>

          {/* Rewards & progress analytics */}
          <SectionCard title="Rewards & Progress Analytics"
            subtitle="XP activity and badges by category"
            action={
              <SegmentedControl label="Analytics range" value={range}
                onChange={setRange}
                options={[{ value: "7d", label: "7D" },
                          { value: "30d", label: "30D" },
                          { value: "all", label: "All" }]} />}>
            <ActivityLineChart points={d.analytics[range]} />
            <div className="mt-5 border-t border-[#EFF6FF] pt-5">
              <h3 className="mb-3 text-sm font-bold text-[#0a2540]">
                Badges by category</h3>
              <DonutChart byCategory={d.badges_by_category} />
            </div>
          </SectionCard>
        </div>

        <div className="min-w-0 space-y-5 xl:col-span-2">
          {/* Active challenges */}
          <SectionCard title="Active Challenges"
            action={<Link href="/student/challenges"
              className="text-sm font-semibold text-[#0077e6] hover:underline">
              View All</Link>}>
            {d.active_challenges.length === 0 ? (
              <EmptyNote>
                No active challenges right now. Daily and weekly challenges
                refresh automatically.
              </EmptyNote>
            ) : (
              <div className="space-y-3">
                {d.active_challenges.slice(0, 4).map((c) => (
                  <ChallengeCard key={c.id} challenge={c} />))}
              </div>
            )}
          </SectionCard>

          {/* Leaderboard preview */}
          <SectionCard title="Leaderboard"
            subtitle={d.leaderboard_position.rank
              ? `Your ${boardWindow} rank: #${d.leaderboard_position.rank}${d.leaderboard_position.opted_in ? "" : " (private)"}`
              : "Earn XP to get ranked"}
            action={
              <SegmentedControl label="Leaderboard window" value={boardWindow}
                onChange={setBoardWindow}
                options={[{ value: "weekly", label: "Weekly" },
                          { value: "monthly", label: "Monthly" }]} />}>
            {board.isLoading ? (
              <p className="text-sm text-[#5B7290]">Loading leaderboard…</p>
            ) : board.isError || !board.data ? (
              <EmptyNote>Leaderboard is unavailable right now.</EmptyNote>
            ) : (
              <>
                <LeaderboardTable items={board.data.items} compact />
                <Link href="/student/leaderboard"
                  className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
                  <BarChart3 className="h-4 w-4" aria-hidden /> Full leaderboard
                </Link>
              </>
            )}
          </SectionCard>

          {/* Study session */}
          <SectionCard title="Study Session"
            subtitle="Timed focus that counts toward streaks and challenges">
            <StudySessionWidget />
          </SectionCard>
        </div>
      </div>

      {/* Quick actions */}
      <nav aria-label="Gamification quick actions"
        className="flex flex-wrap gap-3">
        <Link href="/student/achievements/badges" className={primaryLinkCls}>
          <Award className="h-4 w-4" aria-hidden /> All Badges</Link>
        <Link href="/student/challenges" className={outlineLinkCls}>
          <Target className="h-4 w-4" aria-hidden /> Challenges</Link>
        <Link href="/student/leaderboard" className={outlineLinkCls}>
          <TrendingUp className="h-4 w-4" aria-hidden /> Leaderboard</Link>
        <Link href="/student/xp-history" className={outlineLinkCls}>
          <History className="h-4 w-4" aria-hidden /> XP History</Link>
        <Link href="/student/rewards" className={outlineLinkCls}>
          <Gift className="h-4 w-4" aria-hidden /> Rewards</Link>
        <span className="inline-flex items-center gap-1.5 px-2 text-sm text-[#5B7290]">
          <Flame className="h-4 w-4 text-amber-500" aria-hidden />
          {d.streak.current_streak}-day streak
        </span>
      </nav>
    </div>
  );
}

export default function AchievementsPage() {
  return (
    <RoleShell role="STUDENT" title="Achievements"
      subtitle="Your level, XP, streak, badges, challenges and rewards.">
      <Inner />
    </RoleShell>
  );
}
