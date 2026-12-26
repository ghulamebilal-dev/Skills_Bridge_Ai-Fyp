"use client";
/** Phase 05 gamification shared components: hexagon badges, level shield,
 * animated XP bars, streak/challenge/leaderboard cards, SVG donut + line
 * charts, celebration modal, study-session widget and settings card.
 * Lucide icons only; animations are reduced-motion safe. All values come
 * from the /phase05 API — nothing is hardcoded. */
import Link from "next/link";
import { createElement, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Award, BadgeCheck, BookOpen, CalendarCheck, CalendarHeart, CheckCircle2,
  Compass, Crown, Flag, Flame, Footprints, Frame, Gem, Gift, GraduationCap,
  Hammer, Library, Lock, Medal, Microscope, Minus, Play, Route, Snowflake,
  Sparkles, Square, Star, Target, Timer, TrendingDown, TrendingUp, Trophy,
  Users, X, Zap, type LucideIcon,
} from "lucide-react";
import { fmtDate } from "@/lib/phase02";
import { EmptyNote, outlineLinkCls, primaryLinkCls, SectionCard } from "@/components/role-shell";
import { Button, Field, Input, Select } from "@/components/ui";
import {
  categoryLabel, endStudySession, getGamificationDashboard,
  getGamificationSettings, heartbeatStudySession, NOTIFICATION_CATEGORIES,
  prettyKey, putGamificationSettings, startStudySession, TIMEZONES,
  type BadgeItem, type ChallengeItem, type DailyGoal,
  type GamificationDashboard, type LeaderboardEntry, type LevelInfo,
  type StreakInfo, type StudySession,
} from "@/lib/phase05";

/* ------------------------------------------------------------------ icons */

const ICONS: Record<string, LucideIcon> = {
  award: Award, "badge-check": BadgeCheck, "book-open": BookOpen,
  "calendar-check": CalendarCheck, "calendar-heart": CalendarHeart,
  compass: Compass, crown: Crown, flag: Flag, flame: Flame, frame: Frame,
  footprints: Footprints, gem: Gem, gift: Gift,
  "graduation-cap": GraduationCap, hammer: Hammer, library: Library,
  medal: Medal, microscope: Microscope, route: Route, sparkles: Sparkles,
  star: Star, target: Target, "trending-up": TrendingUp, trophy: Trophy,
  users: Users, zap: Zap,
};
export const gamificationIcon = (name?: string | null): LucideIcon =>
  (name && ICONS[name]) || Award;

/** Renders the Lucide icon for a backend icon name (badge/level/reward). */
export function GamificationIcon({ name, className, style }: {
  name?: string | null; className?: string; style?: React.CSSProperties;
}) {
  return createElement(gamificationIcon(name),
    { className, style, "aria-hidden": true });
}

const CATEGORY_GRADIENTS: Record<string, string> = {
  getting_started: "from-[#00c2ff] to-[#0077ff]",
  streaks: "from-amber-400 to-orange-600",
  courses: "from-violet-500 to-indigo-700",
  exploration: "from-teal-400 to-emerald-600",
  assessments: "from-rose-400 to-red-600",
  challenges: "from-fuchsia-500 to-purple-700",
  milestones: "from-yellow-400 to-amber-600",
  community: "from-sky-400 to-blue-600",
};
const gradientFor = (category?: string) =>
  (category && CATEGORY_GRADIENTS[category]) || "from-[#00c2ff] to-[#0077ff]";

const DONUT_COLORS = ["#0077ff", "#00c2ff", "#f59e0b", "#8b5cf6", "#10b981",
  "#f43f5e", "#6366f1", "#14b8a6", "#eab308", "#ec4899"];

export const fmtXp = (n: number) => `${n.toLocaleString("en-US")} XP`;

export function endsIn(iso?: string | null): string {
  if (!iso) return "";
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return "ended";
  const hours = Math.floor(ms / 3_600_000);
  if (hours < 1) return `ends in ${Math.max(1, Math.floor(ms / 60_000))}m`;
  if (hours < 48) return `ends in ${hours}h`;
  const days = Math.floor(hours / 24);
  if (days > 365) return "ongoing";
  return `ends in ${days}d`;
}

/* ------------------------------------------------------------------ atoms */

export function SegmentedControl<T extends string>({ options, value, onChange, label }: {
  options: { value: T; label: string }[]; value: T;
  onChange: (v: T) => void; label: string;
}) {
  return (
    <div role="tablist" aria-label={label}
      className="inline-flex flex-wrap gap-1 rounded-full border border-[#DCE8F7] bg-[#F5F9FF] p-1">
      {options.map((o) => (
        <button key={o.value} type="button" role="tab"
          aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition motion-reduce:transition-none ${
            value === o.value
              ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white shadow-[0_4px_14px_rgba(0,144,255,0.4)]"
              : "text-[#47617f] hover:bg-white hover:text-[#0a2540]"}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function XpBar({ percent, label, rightLabel, height = "h-3" }: {
  percent: number; label?: string; rightLabel?: string; height?: string;
}) {
  const pct = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const raf = requestAnimationFrame(() => setWidth(pct));
    return () => cancelAnimationFrame(raf);
  }, [pct]);
  return (
    <div>
      {(label || rightLabel) && (
        <p className="mb-1.5 flex items-baseline justify-between gap-2 text-xs font-medium text-[#5B7290]">
          <span>{label}</span>
          <span className="font-bold text-[#0077e6]">
            {rightLabel ?? `${Math.round(pct)}%`}</span>
        </p>
      )}
      <div className={`${height} overflow-hidden rounded-full bg-[#EFF6FF]`}
        role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0}
        aria-valuemax={100} aria-label={label ?? "XP progress"}>
        <div className="h-full rounded-full bg-gradient-to-r from-[#0077ff] via-[#00a2ff] to-[#00c2ff] shadow-[0_0_12px_rgba(0,194,255,0.55)] transition-[width] duration-700 ease-out motion-reduce:transition-none"
          style={{ width: `${width}%` }} />
      </div>
    </div>
  );
}

const HEX = "polygon(50% 0%, 100% 25%, 100% 75%, 50% 100%, 0% 75%, 0% 25%)";

export function BadgeHexagon({ icon, category, earned, size = 76, name }: {
  icon?: string | null; category?: string; earned: boolean;
  size?: number; name?: string;
}) {
  return (
    <div className="relative shrink-0" style={{ width: size, height: size * 1.12 }}
      role="img" aria-label={name ? `${name} badge${earned ? "" : " (locked)"}` : undefined}>
      <div className={`absolute inset-0 ${earned
          ? `bg-gradient-to-b ${gradientFor(category)}`
          : "bg-gradient-to-b from-slate-300 to-slate-400"}`}
        style={{ clipPath: HEX }} />
      <div className={`absolute flex items-center justify-center ${earned
          ? "bg-gradient-to-b from-[#0a2a5e] to-[#041544] text-[#7dd3fc]"
          : "bg-gradient-to-b from-slate-100 to-slate-200 text-slate-400"}`}
        style={{ clipPath: HEX, inset: Math.max(3, size * 0.055) }}>
        <GamificationIcon name={icon} style={{ width: size * 0.42, height: size * 0.42 }} />
      </div>
      {!earned && (
        <span className="absolute -bottom-1 -right-1 flex h-6 w-6 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-500 shadow">
          <Lock className="h-3.5 w-3.5" aria-hidden />
        </span>
      )}
    </div>
  );
}

export function BadgeTile({ badge }: { badge: BadgeItem }) {
  return (
    <div className={`flex flex-col items-center rounded-2xl border p-4 text-center ${
      badge.earned
        ? "border-[#bfe3ff] bg-gradient-to-b from-white to-[#eff8ff]"
        : "border-[#DCE8F7] bg-[#F8FBFF]"}`}>
      <BadgeHexagon icon={badge.icon} category={badge.category}
        earned={badge.earned} name={badge.name} />
      <p className={`mt-3 text-sm font-bold ${badge.earned ? "text-[#0a2540]" : "text-[#5B7290]"}`}>
        {badge.name}</p>
      <p className="mt-0.5 line-clamp-2 text-xs text-[#5B7290]">{badge.description}</p>
      {badge.earned ? (
        <p className="mt-2 inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
          <CheckCircle2 className="h-3 w-3" aria-hidden />
          Earned{badge.awarded_at ? ` ${fmtDate(badge.awarded_at)}` : ""}
        </p>
      ) : (
        <div className="mt-2.5 w-full">
          <XpBar percent={badge.progress_percent} height="h-2"
            label={`${badge.progress} / ${badge.threshold}`} />
          {!badge.is_active && (
            <p className="mt-1 text-[11px] font-semibold text-[#5B7290]">Coming soon</p>)}
        </div>
      )}
    </div>
  );
}

export function LevelShield({ level, size = 92 }: { level: LevelInfo; size?: number }) {
  const shield = "polygon(50% 0%, 100% 14%, 100% 55%, 50% 100%, 0% 55%, 0% 14%)";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size * 1.14 }}
      role="img" aria-label={`Level ${level.level}, ${level.name}`}>
      <div className="absolute inset-0 bg-gradient-to-b from-[#00c2ff] to-[#0077ff]"
        style={{ clipPath: shield }} />
      <div className="sb-navy-bg absolute flex flex-col items-center justify-center text-white"
        style={{ clipPath: shield, inset: Math.max(3, size * 0.05) }}>
        <GamificationIcon name={level.icon} className="text-[#00c2ff]" style={{ width: size * 0.3, height: size * 0.3 }} />
        <span className="font-extrabold leading-none" style={{ fontSize: size * 0.34 }}>
          {level.level}</span>
        <span className="text-[10px] font-bold uppercase tracking-widest text-blue-100/80">
          Level</span>
      </div>
    </div>
  );
}

export function RankChange({ change }: { change: number | null }) {
  if (change === null || change === undefined) {
    return <span className="text-xs text-[#5B7290]" title="No previous period rank">—</span>;
  }
  if (change === 0) {
    return (
      <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-[#5B7290]"
        title="Same rank as previous period">
        <Minus className="h-3.5 w-3.5" aria-hidden />0</span>);
  }
  const up = change > 0;
  return (
    <span className={`inline-flex items-center gap-0.5 text-xs font-bold ${
      up ? "text-emerald-600" : "text-red-600"}`}
      title={`${up ? "Up" : "Down"} ${Math.abs(change)} since previous period`}>
      {up ? <TrendingUp className="h-3.5 w-3.5" aria-hidden />
          : <TrendingDown className="h-3.5 w-3.5" aria-hidden />}
      {Math.abs(change)}
    </span>
  );
}

/* ------------------------------------------------------------------ cards */

export function StreakCard({ streak, dailyGoal }: {
  streak: StreakInfo; dailyGoal?: DailyGoal;
}) {
  const last14 = streak.calendar_90d.slice(-14);
  return (
    <div>
      <div className="flex items-center gap-4">
        <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-amber-400 to-orange-600 text-white shadow-[0_10px_24px_rgba(245,158,11,0.45)]">
          <Flame className="h-8 w-8" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-3xl font-extrabold leading-tight text-[#0a2540]">
            {streak.current_streak} day{streak.current_streak === 1 ? "" : "s"}
          </p>
          <p className="text-sm text-[#5B7290]">
            Current streak · longest {streak.longest_streak} ·{" "}
            {streak.total_active_days} active days
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs font-semibold">
            <span className={streak.active_today ? "text-emerald-600" : "text-[#5B7290]"}>
              {streak.active_today ? "Active today" : "Not active yet today"}
            </span>
            <span className="inline-flex items-center gap-1 text-[#0077e6]">
              <Snowflake className="h-3.5 w-3.5" aria-hidden />
              {streak.freezes_banked}/{streak.max_freezes} streak freezes banked
            </span>
          </p>
        </div>
      </div>
      <div className="mt-4 flex items-end justify-between gap-1" aria-hidden>
        {last14.map((d) => (
          <span key={d.date} title={`${d.date}${d.active ? " · active" : ""}`}
            className={`h-8 flex-1 rounded-md ${
              d.active ? "bg-gradient-to-t from-[#0077ff] to-[#00c2ff]"
                : d.freeze_used ? "bg-sky-200" : "bg-[#EFF6FF]"}`} />
        ))}
      </div>
      <p className="mt-1 flex justify-between text-[11px] text-[#5B7290]">
        <span>Last 14 days</span><span>{streak.timezone}</span>
      </p>
      {dailyGoal && (
        <div className="mt-4 rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-3.5">
          <XpBar percent={dailyGoal.target_minutes
              ? Math.min(100, 100 * dailyGoal.minutes / dailyGoal.target_minutes)
              : 0}
            label={`Daily goal · ${dailyGoal.minutes}/${dailyGoal.target_minutes} study minutes`}
            rightLabel={dailyGoal.met ? "Met" : `${dailyGoal.activity_count} activities`} />
          <p className="mt-1.5 text-xs text-[#5B7290]">{dailyGoal.rule}</p>
        </div>
      )}
    </div>
  );
}

const DIFFICULTY_TONE: Record<string, string> = {
  EASY: "bg-emerald-100 text-emerald-800",
  MEDIUM: "bg-amber-100 text-amber-900",
  HARD: "bg-rose-100 text-rose-800",
};

export function ChallengeCard({ challenge }: { challenge: ChallengeItem }) {
  const done = challenge.status === "COMPLETED";
  const expired = challenge.status === "EXPIRED";
  return (
    <article className={`rounded-2xl border p-4 ${
      done ? "border-emerald-200 bg-emerald-50/60"
        : expired ? "border-[#DCE8F7] bg-[#F8FBFF] opacity-75"
        : "border-[#DCE8F7] bg-white"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate font-bold text-[#0a2540]">{challenge.title}</h3>
          <p className="mt-0.5 line-clamp-2 text-sm text-[#5B7290]">
            {challenge.description}</p>
        </div>
        <span className="shrink-0 rounded-full bg-gradient-to-r from-[#00b4ff] to-[#0077ff] px-2.5 py-1 text-xs font-bold text-white">
          +{challenge.reward_xp} XP
        </span>
      </div>
      <div className="mt-3">
        <XpBar percent={challenge.progress_percent}
          label={`${challenge.progress} / ${challenge.target} · ${prettyKey(challenge.metric)}`} />
      </div>
      <p className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
        <span className={`rounded-full px-2 py-0.5 ${DIFFICULTY_TONE[challenge.difficulty] ?? "bg-[#EFF6FF] text-[#0077e6]"}`}>
          {prettyKey(challenge.difficulty.toLowerCase())}</span>
        <span className="rounded-full bg-[#EFF6FF] px-2 py-0.5 text-[#0077e6]">
          {prettyKey(challenge.period_type.toLowerCase())}</span>
        {done ? (
          <span className="inline-flex items-center gap-1 text-emerald-700">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
            Completed{challenge.completed_at ? ` ${fmtDate(challenge.completed_at)}` : ""}
            {challenge.xp_awarded > 0 ? ` · +${challenge.xp_awarded} XP awarded` : ""}
          </span>
        ) : expired ? (
          <span className="text-[#5B7290]">Expired{challenge.window_end ? ` ${fmtDate(challenge.window_end)}` : ""}</span>
        ) : (
          <span className="inline-flex items-center gap-1 text-[#5B7290]">
            <Timer className="h-3.5 w-3.5" aria-hidden />{endsIn(challenge.window_end)}
          </span>
        )}
      </p>
    </article>
  );
}

export function LeaderboardTable({ items, compact = false }: {
  items: LeaderboardEntry[]; compact?: boolean;
}) {
  if (items.length === 0) {
    return (
      <EmptyNote>
        No students have opted in to this leaderboard yet. Opt in below to be
        the first name on the board.
      </EmptyNote>
    );
  }
  const medal = ["from-yellow-300 to-amber-500 text-amber-950",
    "from-slate-200 to-slate-400 text-slate-800",
    "from-amber-500 to-orange-700 text-white"];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[420px] text-left text-sm">
        <thead>
          <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
            <th className="py-2 pr-3 font-semibold">Rank</th>
            <th className="py-2 pr-3 font-semibold">Student</th>
            {!compact && <th className="py-2 pr-3 font-semibold">Level</th>}
            {!compact && <th className="py-2 pr-3 font-semibold">Badges</th>}
            <th className="py-2 pr-3 text-right font-semibold">XP</th>
            <th className="py-2 text-right font-semibold">Change</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#EFF6FF]">
          {items.map((e) => (
            <tr key={`${e.rank}-${e.display_name}`}
              className={e.is_you ? "bg-[#EFF6FF] font-semibold" : ""}>
              <td className="py-2.5 pr-3">
                <span className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-extrabold ${
                  e.rank <= 3 ? `bg-gradient-to-br ${medal[e.rank - 1]}`
                    : "bg-[#F5F9FF] text-[#47617f]"}`}>
                  {e.rank}
                </span>
              </td>
              <td className="py-2.5 pr-3">
                <span className="flex items-center gap-2.5">
                  <span aria-hidden className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#0B5ED7] text-xs font-bold text-white">
                    {e.display_name.split(" ").filter(Boolean).slice(0, 2)
                      .map((w) => w[0]).join("").toUpperCase() || "?"}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-[#0a2540]">
                      {e.display_name}{e.is_you ? " (you)" : ""}
                    </span>
                    {e.equipped.title && (
                      <span className="block truncate text-[11px] font-semibold text-[#0077e6]">
                        {e.equipped.title.name}</span>)}
                  </span>
                </span>
              </td>
              {!compact && <td className="py-2.5 pr-3 text-[#47617f]">{e.level}</td>}
              {!compact && <td className="py-2.5 pr-3 text-[#47617f]">{e.badges_count}</td>}
              <td className="py-2.5 pr-3 text-right font-bold text-[#0a2540]">
                {e.xp.toLocaleString("en-US")}</td>
              <td className="py-2.5 text-right"><RankChange change={e.rank_change} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ------------------------------------------------------------------ charts */

export function DonutChart({ byCategory }: {
  byCategory: Record<string, { earned: number; total: number }>;
}) {
  const entries = Object.entries(byCategory)
    .sort((a, b) => b[1].total - a[1].total);
  const earnedTotal = entries.reduce((s, [, v]) => s + v.earned, 0);
  const total = entries.reduce((s, [, v]) => s + v.total, 0);
  const R = 62, C = 2 * Math.PI * R;
  const segments = entries.map(([category, v], i) => {
    const frac = total ? v.earned / total : 0;
    const before = total
      ? entries.slice(0, i).reduce((sum, [, x]) => sum + x.earned, 0) / total
      : 0;
    return { category, ...v, color: DONUT_COLORS[i % DONUT_COLORS.length],
      dash: frac * C, offset: -before * C };
  });
  return (
    <div className="flex flex-wrap items-center gap-5">
      <div className="relative shrink-0">
        <svg width="168" height="168" viewBox="0 0 168 168" role="img"
          aria-label={`Badges earned by category: ${earnedTotal} of ${total}`}>
          <circle cx="84" cy="84" r={R} fill="none" stroke="#EFF6FF" strokeWidth="22" />
          {segments.filter((s) => s.dash > 0).map((s) => (
            <circle key={s.category} cx="84" cy="84" r={R} fill="none"
              stroke={s.color} strokeWidth="22"
              strokeDasharray={`${Math.max(0, s.dash - 2)} ${C - s.dash + 2}`}
              strokeDashoffset={s.offset}
              transform="rotate(-90 84 84)" strokeLinecap="butt">
              <title>{categoryLabel(s.category)}: {s.earned} of {s.total} earned</title>
            </circle>
          ))}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-extrabold text-[#0a2540]">{earnedTotal}</span>
          <span className="text-xs font-semibold text-[#5B7290]">of {total} badges</span>
        </div>
      </div>
      <ul className="min-w-[180px] flex-1 space-y-1.5 text-sm">
        {segments.map((s) => (
          <li key={s.category} className="flex items-center gap-2">
            <span aria-hidden className="h-3 w-3 shrink-0 rounded"
              style={{ background: s.color }} />
            <span className="min-w-0 flex-1 truncate text-[#47617f]">
              {categoryLabel(s.category)}</span>
            <span className="font-bold text-[#0a2540]">{s.earned}/{s.total}</span>
          </li>
        ))}
        {entries.length === 0 && (
          <li className="text-[#5B7290]">No badge categories yet.</li>)}
      </ul>
    </div>
  );
}

export function ActivityLineChart({ points }: {
  points: { date: string; xp: number; activity_count: number; minutes: number }[];
}) {
  const W = 640, H = 220, PAD = { l: 44, r: 12, t: 14, b: 30 };
  const max = Math.max(10, ...points.map((p) => p.xp));
  const x = (i: number) => PAD.l + (points.length <= 1
    ? (W - PAD.l - PAD.r) / 2
    : i * (W - PAD.l - PAD.r) / (points.length - 1));
  const y = (v: number) => PAD.t + (1 - v / max) * (H - PAD.t - PAD.b);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.xp).toFixed(1)}`).join(" ");
  const area = points.length
    ? `${line} L${x(points.length - 1).toFixed(1)},${y(0)} L${x(0).toFixed(1)},${y(0)} Z` : "";
  const totalXp = points.reduce((s, p) => s + p.xp, 0);
  const labelIdx = points.length
    ? [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])] : [];
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
        aria-label={`XP earned per day chart, ${totalXp} XP in this period`}>
        <defs>
          <linearGradient id="sb05-area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#00c2ff" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#0077ff" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(max * f)} y2={y(max * f)}
              stroke="#DCE8F7" strokeDasharray="3 4" />
            <text x={PAD.l - 6} y={y(max * f) + 4} textAnchor="end"
              fontSize="11" fill="#5B7290">{Math.round(max * f)}</text>
          </g>
        ))}
        {area && <path d={area} fill="url(#sb05-area)" />}
        {line && <path d={line} fill="none" stroke="#0077ff" strokeWidth="2.5"
          strokeLinejoin="round" strokeLinecap="round" />}
        {points.map((p, i) => (
          <circle key={p.date} cx={x(i)} cy={y(p.xp)} r={p.xp > 0 ? 3.5 : 2}
            fill={p.xp > 0 ? "#00a2ff" : "#c9def7"} stroke="#fff" strokeWidth="1.2">
            <title>{p.date}: {p.xp} XP · {p.activity_count} activities · {p.minutes} min</title>
          </circle>
        ))}
        {labelIdx.map((i) => (
          <text key={i} x={x(i)} y={H - 8} fontSize="11" fill="#5B7290"
            textAnchor={i === 0 ? "start" : i === points.length - 1 ? "end" : "middle"}>
            {points[i].date.slice(5)}
          </text>
        ))}
      </svg>
      <p className="mt-1 text-xs text-[#5B7290]">
        {totalXp > 0
          ? `${fmtXp(totalXp)} earned in this period. Hover a point for daily detail.`
          : "No XP in this period yet. Complete a lesson, assessment or milestone to start the line."}
      </p>
    </div>
  );
}

/* -------------------------------------------------------------- celebration */

const SEEN_KEY = "skillbridge_phase05_seen";

/** Shows a one-time celebration when the level or earned-badge count has
 * increased since the last visit (localStorage last-seen). First visit
 * seeds silently so pre-existing progress does not celebrate. */
export function CelebrationWatcher({ dashboard }: { dashboard: GamificationDashboard }) {
  const [message, setMessage] = useState<{ title: string; body: string } | null>(null);
  const checked = useRef(false);
  useEffect(() => {
    if (checked.current) return;
    checked.current = true;
    const now = { level: dashboard.level.level, badges: dashboard.badges_earned };
    let seen: { level: number; badges: number } | null = null;
    try {
      const raw = localStorage.getItem(SEEN_KEY);
      if (raw) seen = JSON.parse(raw);
    } catch { seen = null; }
    try { localStorage.setItem(SEEN_KEY, JSON.stringify(now)); } catch { /* private mode */ }
    if (!seen) return;
    /* eslint-disable react-hooks/set-state-in-effect -- one-time sync from
       localStorage last-seen level/badges on mount */
    if (now.level > seen.level) {
      setMessage({
        title: `Level ${now.level}: ${dashboard.level.name}`,
        body: dashboard.level.benefits
          ?? "You levelled up. Keep the momentum going.",
      });
    } else if (now.badges > seen.badges) {
      const fresh = dashboard.badges_recent
        .slice(0, now.badges - seen.badges).map((b) => b.name);
      setMessage({
        title: fresh.length > 1 ? "New badges earned" : "New badge earned",
        body: fresh.length
          ? `You earned ${fresh.join(", ")}. See it in your achievements.`
          : "You earned a new badge. See it in your achievements.",
      });
    }
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [dashboard]);
  useEffect(() => {
    if (!message) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setMessage(null); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [message]);
  if (!message) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#020b2e]/60 p-4"
      role="dialog" aria-modal="true" aria-label={message.title}>
      <div className="sb-fade-up relative w-full max-w-sm rounded-3xl bg-white p-6 text-center shadow-2xl motion-reduce:animate-none">
        <span aria-hidden className="absolute left-1/2 top-10 h-24 w-24 -translate-x-1/2 animate-ping rounded-full bg-cyan-300/30 motion-reduce:hidden" />
        <button type="button" aria-label="Dismiss celebration"
          onClick={() => setMessage(null)}
          className="absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-full bg-[#F5F9FF] text-[#47617f] hover:bg-[#EFF6FF]">
          <X className="h-4 w-4" aria-hidden />
        </button>
        <span className="relative mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-[#00c2ff] to-[#0077ff] text-white shadow-[0_14px_34px_rgba(0,144,255,0.5)]">
          <Trophy className="h-10 w-10" aria-hidden />
        </span>
        <h2 className="mt-4 text-xl font-extrabold text-[#0a2540]">{message.title}</h2>
        <p className="mt-1.5 text-sm text-[#5B7290]">{message.body}</p>
        <div className="mt-5 flex justify-center gap-3">
          <Link href="/student/achievements/badges" className={outlineLinkCls}
            onClick={() => setMessage(null)}>View badges</Link>
          <button type="button" className={primaryLinkCls}
            onClick={() => setMessage(null)}>Keep learning</button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------ study session */

const SESSION_KEY = "skillbridge_phase05_study_session";

export function StudySessionWidget() {
  const queryClient = useQueryClient();
  const [subject, setSubject] = useState("");
  const [active, setActive] = useState<{ id: string; startedAt: number;
    subject: string | null } | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [result, setResult] = useState<StudySession | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(SESSION_KEY);
      // eslint-disable-next-line react-hooks/set-state-in-effect -- restore persisted session after mount (SSR-safe)
      if (raw) setActive(JSON.parse(raw));
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    if (!active) return;
    const tick = () => setElapsed(Math.floor((Date.now() - active.startedAt) / 1000));
    tick();
    const timer = setInterval(tick, 1000);
    const beat = setInterval(() => {
      heartbeatStudySession(active.id).catch(() =>
        setNote("Heartbeat failed — keep this tab open and check your connection."));
    }, 60_000);
    return () => { clearInterval(timer); clearInterval(beat); };
  }, [active]);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["phase05"] });
  };
  const start = useMutation({
    mutationFn: () => startStudySession(subject.trim() || undefined),
    onSuccess: (s) => {
      const value = { id: s.id, startedAt: new Date(s.started_at).getTime(),
        subject: s.subject };
      setActive(value); setResult(null); setNote(null);
      try { sessionStorage.setItem(SESSION_KEY, JSON.stringify(value)); } catch { /* ignore */ }
    },
    onError: (e) => setNote((e as Error).message),
  });
  const end = useMutation({
    mutationFn: () => endStudySession(active!.id),
    onSuccess: (s) => {
      setResult(s); setActive(null); setNote(null);
      try { sessionStorage.removeItem(SESSION_KEY); } catch { /* ignore */ }
      invalidate();
    },
    onError: (e) => setNote((e as Error).message),
  });

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");
  return (
    <div>
      {active ? (
        <div className="flex flex-wrap items-center gap-4">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#00c2ff] to-[#0077ff] text-white">
            <Timer className="h-7 w-7" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-2xl font-extrabold tabular-nums text-[#0a2540]">
              {mm}:{ss}</p>
            <p className="text-sm text-[#5B7290]">
              Studying{active.subject ? ` · ${active.subject}` : ""}. A session
              counts from 10 minutes with heartbeats every minute.
            </p>
          </div>
          <Button variant="outline" disabled={end.isPending}
            onClick={() => end.mutate()}>
            <Square className="h-4 w-4" aria-hidden />
            {end.isPending ? "Ending…" : "End session"}
          </Button>
        </div>
      ) : (
        <form className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
          <div className="min-w-[200px] flex-1">
            <Field label="Subject (optional)">
              <Input value={subject} onChange={(e) => setSubject(e.target.value)}
                placeholder="e.g. Data Structures" maxLength={120} />
            </Field>
          </div>
          <Button type="submit" disabled={start.isPending}>
            <Play className="h-4 w-4" aria-hidden />
            {start.isPending ? "Starting…" : "Start study session"}
          </Button>
          <p className="w-full text-xs text-[#5B7290]">
            Valid sessions (10+ minutes) count toward your streak, daily goal
            and study challenges. Duration is measured by the server.
          </p>
        </form>
      )}
      {result && !active && (
        <p className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
          role="status">
          Session ended: {result.duration_minutes ?? 0} minutes ·{" "}
          {result.is_valid
            ? "valid — counted toward your streak and daily goal."
            : "not valid yet (needs 10+ minutes with heartbeats), so it did not count."}
          {result.daily_goal
            ? ` Daily goal: ${result.daily_goal.minutes}/${result.daily_goal.target_minutes} minutes${result.daily_goal.met ? " (met)" : ""}.`
            : ""}
          {result.streak ? ` Current streak: ${result.streak.current_streak} days.` : ""}
        </p>
      )}
      {note && (
        <p className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          role="alert">{note}</p>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- settings */

export function GamificationSettingsCard() {
  const queryClient = useQueryClient();
  const q = useQuery({ queryKey: ["phase05", "settings"],
    queryFn: getGamificationSettings, retry: 1 });
  type Draft = {
    optIn: boolean; displayMode: string; alias: string; showAvatar: boolean;
    timezone: string; xpNotify: string; prefs: Record<string, boolean>;
  };
  const [edits, setEdits] = useState<Partial<Draft>>({});
  const [status, setStatus] = useState<string | null>(null);
  const draft: Draft | null = q.data ? {
    optIn: q.data.leaderboard_opt_in, displayMode: q.data.display_mode,
    alias: q.data.alias ?? "", showAvatar: q.data.show_avatar,
    timezone: q.data.timezone, xpNotify: q.data.xp_notify_mode,
    prefs: { ...q.data.notification_prefs }, ...edits,
  } : null;
  const setDraft = (next: Draft) => setEdits(next);

  const save = useMutation({
    mutationFn: () => putGamificationSettings({
      leaderboard_opt_in: draft!.optIn, display_mode: draft!.displayMode,
      alias: draft!.alias.trim() || null, show_avatar: draft!.showAvatar,
      timezone: draft!.timezone, xp_notify_mode: draft!.xpNotify,
      notification_prefs: draft!.prefs,
    }),
    onSuccess: (data) => {
      setEdits({});
      setStatus("Gamification settings saved.");
      queryClient.setQueryData(["phase05", "settings"], data);
      void queryClient.invalidateQueries({ queryKey: ["phase05", "leaderboard"] });
      void queryClient.invalidateQueries({ queryKey: ["phase05", "dashboard"] });
    },
    onError: (e) => setStatus((e as Error).message),
  });

  if (q.isLoading || !draft) {
    return <p className="text-sm text-[#5B7290]">Loading your gamification settings…</p>;
  }
  if (q.isError) {
    return <EmptyNote>Could not load gamification settings. Please retry shortly.</EmptyNote>;
  }
  const zones = TIMEZONES.includes(draft.timezone as typeof TIMEZONES[number])
    ? [...TIMEZONES] : [draft.timezone, ...TIMEZONES];
  const toggleCls = "flex items-center justify-between gap-3 rounded-xl border border-[#DCE8F7] bg-[#F8FBFF] px-3.5 py-2.5 text-sm font-medium text-[#0a2540]";
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <label className={toggleCls}>
        <span>Show me on public leaderboards
          <span className="block text-xs font-normal text-[#5B7290]">
            Off by default. Your own rank is always shown to you privately.</span>
        </span>
        <input type="checkbox" checked={draft.optIn}
          onChange={(e) => setDraft({ ...draft, optIn: e.target.checked })}
          className="h-5 w-5 shrink-0 accent-[#0077ff]" />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Display name on leaderboards">
          <Select value={draft.displayMode}
            onChange={(e) => setDraft({ ...draft, displayMode: e.target.value })}>
            <option value="first_initial">First name + last initial</option>
            <option value="full">Full name</option>
            <option value="alias">Alias</option>
          </Select>
        </Field>
        <Field label="Alias">
          <Input value={draft.alias} maxLength={60} placeholder="e.g. CodeExplorer"
            onChange={(e) => setDraft({ ...draft, alias: e.target.value })} />
        </Field>
        <Field label="Timezone (streaks & daily goal)">
          <Select value={draft.timezone}
            onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}>
            {zones.map((z) => <option key={z} value={z}>{z}</option>)}
          </Select>
        </Field>
        <Field label="XP notifications">
          <Select value={draft.xpNotify}
            onChange={(e) => setDraft({ ...draft, xpNotify: e.target.value })}>
            <option value="threshold">Milestones only</option>
            <option value="immediate">Every XP award</option>
            <option value="off">Off</option>
          </Select>
        </Field>
      </div>
      <label className={toggleCls}>
        <span>Show my avatar on leaderboards</span>
        <input type="checkbox" checked={draft.showAvatar}
          onChange={(e) => setDraft({ ...draft, showAvatar: e.target.checked })}
          className="h-5 w-5 shrink-0 accent-[#0077ff]" />
      </label>
      <fieldset>
        <legend className="mb-2 text-sm font-medium text-[#0F2A44]">
          Notification categories</legend>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {NOTIFICATION_CATEGORIES.map((c) => (
            <label key={c} className={toggleCls}>
              <span>{prettyKey(c)}</span>
              <input type="checkbox" checked={draft.prefs[c] ?? true}
                onChange={(e) => setDraft({ ...draft,
                  prefs: { ...draft.prefs, [c]: e.target.checked } })}
                className="h-5 w-5 shrink-0 accent-[#0077ff]" />
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save settings"}
        </Button>
        {status && <p className="text-sm font-medium text-[#47617f]" role="status">{status}</p>}
      </div>
    </form>
  );
}

/* ------------------------------------------------- student dashboard strip */

/** Compact gamification summary for /student. Hides gracefully on error so
 * the Phase 03/04 dashboard sections are never blocked by it. */
export function GamificationSummarySection() {
  const q = useQuery({ queryKey: ["phase05", "dashboard"],
    queryFn: getGamificationDashboard, retry: 1 });
  const d = q.data;
  const activeChallenge = useMemo(
    () => d?.active_challenges.find((c) => c.status === "ACTIVE"),
    [d]);
  if (q.isError || !d) return null;
  const you = d.leaderboard_position;
  const cards = [
    { href: "/student/achievements", icon: Trophy,
      label: `Level ${d.level.level} · ${d.level.name}`,
      value: fmtXp(d.total_xp),
      sub: d.level.next_level
        ? `${d.level.xp_to_next_level} XP to Level ${d.level.next_level.level}`
        : "Top level reached" },
    { href: "/student/achievements", icon: Flame,
      label: "Learning streak",
      value: `${d.streak.current_streak} day${d.streak.current_streak === 1 ? "" : "s"}`,
      sub: d.streak.active_today ? "Active today" : "Learn today to keep it going" },
    { href: "/student/achievements/badges", icon: Award,
      label: "Badges earned",
      value: `${d.badges_earned} / ${d.badges_total}`,
      sub: d.badges_recent[0] ? `Latest: ${d.badges_recent[0].name}` : "Earn your first badge" },
    { href: "/student/challenges", icon: Target,
      label: "Active challenge",
      value: activeChallenge
        ? `${activeChallenge.progress} / ${activeChallenge.target}` : "None active",
      sub: activeChallenge ? activeChallenge.title : "New challenges daily & weekly" },
    { href: "/student/leaderboard", icon: TrendingUp,
      label: "Leaderboard (weekly)",
      value: you.rank ? `#${you.rank}` : "Unranked",
      sub: you.opted_in ? `${you.xp} XP this week`
        : "Private — opt in to appear publicly" },
  ];
  return (
    <SectionCard title="Your Gamification"
      subtitle="XP, level, streak, badges and challenges"
      action={<Link href="/student/achievements"
        className="text-sm font-semibold text-[#0077e6] hover:underline">
        Open Achievements</Link>}>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {cards.map((c) => (
          <Link key={c.label} href={c.href}
            className="sb-card sb-card-hover block min-w-0 p-4">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]">
              <c.icon className="h-5 w-5" aria-hidden />
            </span>
            <span className="mt-2.5 block truncate text-xs font-medium text-[#5B7290]">
              {c.label}</span>
            <span className="block truncate text-xl font-extrabold text-[#0a2540]">
              {c.value}</span>
            <span className="block truncate text-xs text-[#5B7290]">{c.sub}</span>
          </Link>
        ))}
      </div>
      <div className="mt-4">
        <XpBar percent={d.level.progress_percent}
          label={`Level ${d.level.level} progress`}
          rightLabel={d.level.next_level_xp
            ? `${d.total_xp.toLocaleString("en-US")} / ${d.level.next_level_xp.toLocaleString("en-US")} XP`
            : fmtXp(d.total_xp)} />
      </div>
    </SectionCard>
  );
}
