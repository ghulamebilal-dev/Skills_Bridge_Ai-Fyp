"use client";
/** Phase 04 recommendations + learning path components.
 * Codes against the /api/v1/phase04 contract (api() base already includes
 * /api/v1, so paths here start with /phase04). Real API data only; nothing
 * from the reference image is hardcoded. Match score is a ranking score,
 * never presented as a success probability. */
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight, BadgeCheck, Bookmark, BookOpen, CalendarClock, Check,
  CheckCircle2, Clock, Compass, Download, ExternalLink, Eye,
  GraduationCap, Heart, Info, Loader2, Play, RefreshCw, RotateCcw,
  Route, Search, Shuffle, Sparkles, Star, ThumbsDown, ThumbsUp,
  TriangleAlert, UserRound, Users, X, XCircle, type LucideIcon,
} from "lucide-react";
import { api, ApiError, API_URL, getToken, pkr } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, ProgressBar, SectionCard,
  StatCard,
} from "@/components/role-shell";
import { Notice } from "@/components/phase02";
import { Button, ErrorState, Field, Input, Select, Textarea } from "@/components/ui";

/* --------------------------------------------------------------- contract -- */

export type Kind = "teacher" | "course" | "mentor" | "resource";
export type KindPlural = "teachers" | "courses" | "mentors" | "resources";
export type FeedbackAction =
  | "LIKE" | "DISLIKE" | "SAVE" | "UNSAVE" | "NOT_INTERESTED"
  | "RELEVANT" | "CLEAR";

export interface BreakdownPart { score: number; weight: number }
export interface Breakdown {
  content: BreakdownPart; collaborative: BreakdownPart;
  skill_gap: BreakdownPart; goal: BreakdownPart; budget: BreakdownPart;
  availability: BreakdownPart; feedback_adjustment: number;
}
export interface AvailabilitySlot { weekday: number | string; start: string; end: string }
export interface ItemMeta {
  price_pkr?: number | null; hourly_price_pkr?: number | null;
  rating?: number | null; rating_count?: number | null;
  experience_years?: number | null; qualifications?: string | null;
  expertise?: string | null; subjects?: string[] | null;
  availability_summary?: string | null;
  availability?: AvailabilitySlot[] | null; verified?: boolean | null;
  mode?: string | null; level?: string | null; difficulty?: string | null;
  duration_hours?: number | null; provider?: string | null;
  is_sample?: boolean | null; subject?: string | null;
  required_skills?: string[] | null; research_interests?: string[] | null;
  institution?: string | null; overview?: string[] | null;
  source?: string | null; view_url?: string | null;
}
export interface RecItem {
  kind: Kind; item_id: string; title: string; subtitle?: string | null;
  description?: string | null; initials?: string | null;
  match_score: number; breakdown?: Breakdown | null; reasons?: string[];
  saved: boolean; feedback_actions?: string[]; meta?: ItemMeta | null;
}
export interface ProfileSummary {
  completeness: number; skill_level?: string | null;
  latest_score?: number | null; goals?: string[]; interests?: string[];
  weak_areas?: string[]; strong_areas?: string[]; budget?: string | null;
  learning_mode?: string | null; weekly_hours?: number | null;
  cold_start: boolean; missing?: string[];
}
export interface Methodology {
  embedding_label?: string | null;
  weights?: Partial<Record<keyof Omit<Breakdown, "feedback_adjustment">, number>>;
  note?: string | null;
}
export interface Milestone {
  id: string; sort_order: number; topic: string;
  description?: string | null; category?: string | null;
  prerequisites?: string[]; priority?: string | null;
  estimated_hours?: number | null;
  status: "PENDING" | "IN_PROGRESS" | "COMPLETED" | "SKIPPED";
  skip_reason?: string | null;
  resources?: { id: string; title: string }[];
}
export interface LearningPath {
  id: string; goal: string; version?: number;
  weekly_hours?: number | null; estimated_weeks?: number | null;
  total_hours?: number | null; remaining_hours?: number | null;
  progress_percent: number; milestones: Milestone[];
  next_topic?: Milestone | null; completed_count: number; total_count: number;
}
export interface Overview {
  profile: ProfileSummary;
  recommendations: Record<KindPlural, RecItem[]>;
  learning_path: LearningPath | null; methodology?: Methodology | null;
  generated_at?: string | null; profile_version?: number | string | null;
}
interface ListResponse { kind: string; items: RecItem[]; cold_start: boolean; missing?: string[] }
interface FeedbackResponse { kind: string; item_id: string; saved: boolean; actions: string[] }

export const KIND_CONFIG: Record<KindPlural, {
  singular: Kind; label: string; pluralLabel: string; icon: LucideIcon; href: string;
}> = {
  teachers: { singular: "teacher", label: "Teacher", pluralLabel: "Teachers", icon: UserRound, href: "/student/recommendations/teachers" },
  courses: { singular: "course", label: "Course", pluralLabel: "Courses", icon: BookOpen, href: "/student/recommendations/courses" },
  mentors: { singular: "mentor", label: "Mentor", pluralLabel: "Mentors", icon: Users, href: "/student/recommendations/mentors" },
  resources: { singular: "resource", label: "Resource", pluralLabel: "Resources", icon: Compass, href: "/student/recommendations/resources" },
};
const PLURALS = Object.keys(KIND_CONFIG) as KindPlural[];
export const singularOf = (kind: string): Kind =>
  (kind.endsWith("s") ? kind.slice(0, -1) : kind) as Kind;
export const detailHref = (item: RecItem) =>
  `/student/recommendations/detail/${singularOf(item.kind)}/${encodeURIComponent(item.item_id)}`;

/* ---------------------------------------------------------------- helpers -- */

/** Scores may arrive 0-100 or 0-1; normalise to 0-100 for display. */
export const pct = (v: number | null | undefined): number => {
  if (v == null || !Number.isFinite(v)) return 0;
  const n = v > 0 && v <= 1 ? v * 100 : v;
  return Math.max(0, Math.min(100, n));
};
export const matchLabel = (score: number) =>
  pct(score) >= 80 ? "Excellent Match" : pct(score) >= 60 ? "Good Match" : "Fair Match";
const pretty = (v?: string | number | null) =>
  v != null && v !== "" ? String(v).replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "";
export const WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const weekdayName = (d: number | string) =>
  typeof d === "number" ? (WEEKDAY_NAMES[d] ?? `Day ${d + 1}`) : pretty(d);

export function priceText(item: RecItem): string | null {
  const m = item.meta ?? {};
  if (singularOf(item.kind) === "teacher") {
    if (m.hourly_price_pkr == null) return null;
    return m.hourly_price_pkr === 0 ? "Free" : `${pkr(m.hourly_price_pkr)}/hr`;
  }
  if (m.price_pkr == null) return null;
  return m.price_pkr === 0 ? "Free" : pkr(m.price_pkr);
}

export function useOverview() {
  return useQuery({
    queryKey: ["phase04-overview"],
    queryFn: () => api<Overview>("/phase04/overview"),
    retry: 1,
  });
}
function useList(kind: KindPlural, params: URLSearchParams) {
  const qs = params.toString();
  return useQuery({
    queryKey: ["phase04-list", kind, qs],
    queryFn: () => api<ListResponse>(`/phase04/recommendations/${kind}${qs ? `?${qs}` : ""}`),
    retry: 1,
  });
}
function invalidatePhase04(qc: ReturnType<typeof useQueryClient>) {
  void qc.invalidateQueries({ queryKey: ["phase04-overview"] });
  void qc.invalidateQueries({ queryKey: ["phase04-list"] });
  void qc.invalidateQueries({ queryKey: ["phase04-saved"] });
  void qc.invalidateQueries({ queryKey: ["phase04-detail"] });
}

export function Skeletons({ count = 4, label = "Loading recommendations…" }: { count?: number; label?: string }) {
  return (
    <div role="status" aria-label={label} className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="sb-card animate-pulse p-5 motion-reduce:animate-none" aria-hidden>
          <div className="h-12 w-12 rounded-full bg-[#e3eefb]" />
          <div className="mt-4 h-4 w-3/4 rounded bg-[#e3eefb]" />
          <div className="mt-2 h-3 w-1/2 rounded bg-[#eff6ff]" />
          <div className="mt-4 h-3 w-full rounded bg-[#eff6ff]" />
          <div className="mt-2 h-3 w-5/6 rounded bg-[#eff6ff]" />
          <div className="mt-5 h-9 w-full rounded-full bg-[#e3eefb]" />
        </div>
      ))}
      <span className="sr-only">{label}</span>
    </div>
  );
}

function Modal({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-6"
      role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" aria-label="Close dialog" onClick={onClose}
        className="absolute inset-0 bg-[#020b2e]/60" />
      <div className={`relative max-h-[92vh] w-full overflow-y-auto rounded-t-3xl bg-white p-5 shadow-2xl sm:rounded-3xl sm:p-6 ${wide ? "sm:max-w-3xl" : "sm:max-w-lg"}`}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-lg font-extrabold text-[#0f2a44]">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#eff6ff] text-[#0077e6] transition hover:bg-[#e3f2ff]">
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

/* --------------------------------------------------------- shared pieces -- */

export function MatchPill({ score }: { score: number }) {
  const p = Math.round(pct(score));
  const tone = p >= 80 ? "bg-emerald-100 text-emerald-800"
    : p >= 60 ? "bg-[#e3f2ff] text-[#0077e6]" : "bg-amber-100 text-amber-900";
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-extrabold ${tone}`}
      title={`${matchLabel(score)} — a ranking score, not a success probability`}>
      <Sparkles className="h-3.5 w-3.5" aria-hidden /> {p}% match
    </span>
  );
}

export function MatchRing({ score, size = 104, label, sub }: { score: number; size?: number; label?: string; sub?: string }) {
  const p = pct(score);
  const r = (size - 14) / 2;
  const c = 2 * Math.PI * r;
  const id = useId().replaceAll(":", "");
  return (
    <div className="flex flex-col items-center text-center">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" role="img"
          aria-label={`Match score ${Math.round(p)} percent, ${matchLabel(score)}`}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#e3eefb" strokeWidth={9} />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={`url(#${id})`}
            strokeWidth={9} strokeLinecap="round" strokeDasharray={c}
            strokeDashoffset={c - (p / 100) * c}
            className="transition-all motion-reduce:transition-none" />
          <defs>
            <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0077ff" /><stop offset="100%" stopColor="#00d0a8" />
            </linearGradient>
          </defs>
        </svg>
        <span className="absolute inset-0 flex items-center justify-center text-xl font-extrabold text-[#0f2a44]">
          {Math.round(p)}%
        </span>
      </div>
      <p className="mt-1 text-sm font-bold text-[#0f2a44]">{label ?? matchLabel(score)}</p>
      <p className="text-[11px] text-[#5b7290]">{sub ?? "Ranking score, not a success probability"}</p>
    </div>
  );
}

const BREAKDOWN_LABELS: [keyof Omit<Breakdown, "feedback_adjustment">, string][] = [
  ["content", "Content similarity"], ["collaborative", "Similar learners"],
  ["skill_gap", "Skill-gap fit"], ["goal", "Goal alignment"],
  ["budget", "Budget fit"], ["availability", "Availability fit"],
];

export function ScoreBreakdown({ breakdown, methodology }: {
  breakdown?: Breakdown | null; methodology?: Methodology | null;
}) {
  if (!breakdown) {
    return <EmptyNote>No score breakdown was returned for this recommendation yet.</EmptyNote>;
  }
  return (
    <div>
      <h3 className="flex items-center gap-2 font-bold text-[#0f2a44]">
        <Info className="h-4 w-4 text-[#0077e6]" aria-hidden />
        How this match was calculated
      </h3>
      <ul className="mt-3 space-y-2.5">
        {BREAKDOWN_LABELS.map(([key, label]) => {
          const part = breakdown[key];
          if (!part) return null;
          const weight = methodology?.weights?.[key] ?? part.weight;
          return (
            <li key={key}>
              <p className="mb-1 flex flex-wrap justify-between gap-2 text-xs font-medium text-[#5b7290]">
                <span>{label}</span>
                <span>{Math.round(pct(part.score))}% · weight {Math.round(pct(weight))}%</span>
              </p>
              <div className="h-2 overflow-hidden rounded-full bg-[#eff6ff]" role="progressbar"
                aria-valuenow={Math.round(pct(part.score))} aria-valuemin={0} aria-valuemax={100}
                aria-label={`${label} score`}>
                <div className="h-full rounded-full bg-gradient-to-r from-[#0077ff] to-[#00c2ff] transition-all motion-reduce:transition-none"
                  style={{ width: `${pct(part.score)}%` }} />
              </div>
            </li>
          );
        })}
      </ul>
      {breakdown.feedback_adjustment !== 0 && (
        <p className="mt-3 text-xs font-medium text-[#5b7290]">
          Feedback adjustment: {breakdown.feedback_adjustment > 0 ? "+" : ""}
          {Math.round(breakdown.feedback_adjustment)} points from your likes,
          saves and dismissals.
        </p>
      )}
      <p className="mt-3 text-xs leading-relaxed text-[#5b7290]">
        The match score ranks how well this item fits your profile compared with
        other options. It is not a probability of success.
        {methodology?.embedding_label && <> Content similarity uses {methodology.embedding_label}.</>}
        {methodology?.note && <> {methodology.note}</>}
      </p>
    </div>
  );
}

export function ColdStartBanner({ missing }: { missing?: string[] }) {
  return (
    <div className="rounded-3xl border border-amber-200 bg-amber-50 p-5" role="status">
      <p className="flex items-center gap-2 font-extrabold text-amber-900">
        <TriangleAlert className="h-5 w-5" aria-hidden />
        Your recommendations are still warming up
      </p>
      <p className="mt-1 text-sm text-amber-900/80">
        We do not have everything we need yet, so these matches are based on the
        limited information available. Completing the steps below makes them
        noticeably more personal.
      </p>
      {!!missing?.length && (
        <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Missing profile information">
          {missing.map((m) => (
            <li key={m} className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-amber-900">
              Missing: {pretty(m)}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-4 flex flex-wrap gap-2.5">
        <Link href="/student/onboarding" className={primaryLinkCls}>Complete Onboarding</Link>
        <Link href="/student/assessment" className={outlineLinkCls}>Take the Assessment</Link>
        <Link href="/student/preferences" className={outlineLinkCls}>Set Goals &amp; Preferences</Link>
      </div>
    </div>
  );
}

export function MethodologyNote({ methodology }: { methodology?: Methodology | null }) {
  if (!methodology) return null;
  const weights = BREAKDOWN_LABELS
    .map(([key, label]) => ({ label, w: methodology.weights?.[key] }))
    .filter((x) => x.w != null);
  return (
    <SectionCard title="How recommendations work"
      subtitle="Transparent ranking, based on your profile — never paid placement.">
      <div className="space-y-3 text-sm leading-relaxed text-[#47617f]">
        {methodology.embedding_label && (
          <p>Content similarity is computed with <strong className="text-[#0f2a44]">{methodology.embedding_label}</strong>,
            comparing each item with your skills, interests and goals.</p>
        )}
        {!!weights.length && (
          <ul className="flex flex-wrap gap-1.5" aria-label="Ranking weights">
            {weights.map(({ label, w }) => (
              <li key={label} className="rounded-full bg-[#eff6ff] px-2.5 py-1 text-xs font-semibold text-[#0077e6]">
                {label}: {Math.round(pct(w))}%
              </li>
            ))}
          </ul>
        )}
        {methodology.note && <p>{methodology.note}</p>}
        <p>Match scores rank fit against other options; they are not a
          probability that you will succeed. Liking, saving or dismissing items
          adjusts future rankings.</p>
      </div>
    </SectionCard>
  );
}

/* ---------------------------------------------------------------- feedback -- */

export function FeedbackButtons({ item, compact = false }: { item: RecItem; compact?: boolean }) {
  const qc = useQueryClient();
  const [saved, setSaved] = useState(item.saved);
  const [actions, setActions] = useState<string[]>(item.feedback_actions ?? []);
  const [msg, setMsg] = useState<string | null>(null);
  // Re-sync local feedback state when the server item changes (render-time
  // adjustment pattern; avoids setState-in-effect cascades).
  const [prevItem, setPrevItem] = useState(item);
  if (prevItem !== item) {
    setPrevItem(item);
    setSaved(item.saved);
    setActions(item.feedback_actions ?? []);
  }

  const send = useMutation({
    mutationFn: (action: FeedbackAction) => api<FeedbackResponse>("/phase04/feedback", {
      method: "POST",
      body: JSON.stringify({ kind: singularOf(item.kind), item_id: item.item_id, action }),
    }),
    onSuccess: (res, action) => {
      setSaved(res.saved);
      setActions(res.actions ?? []);
      setMsg(action === "NOT_INTERESTED"
        ? "Got it — we will show fewer like this."
        : action === "SAVE" ? "Saved to your list."
        : action === "UNSAVE" ? "Removed from saved."
        : "Thanks, your feedback tunes future matches.");
      invalidatePhase04(qc);
    },
    onError: (e) => setMsg((e as Error).message || "Could not save your feedback."),
  });
  const has = (a: string) => actions.includes(a);
  const btn = (active: boolean) =>
    `inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition motion-reduce:transition-none disabled:opacity-50 ${
      active ? "border-[#0077ff] bg-[#e8f4ff] text-[#062a6e]"
        : "border-[#dce8f7] bg-white text-[#47617f] hover:border-[#00c2ff] hover:text-[#0077e6]"}`;
  return (
    <div>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label={`Feedback for ${item.title}`}>
        <button type="button" className={btn(saved)} aria-pressed={saved}
          disabled={send.isPending}
          onClick={() => send.mutate(saved ? "UNSAVE" : "SAVE")}>
          <Bookmark className={`h-3.5 w-3.5 ${saved ? "fill-[#0077e6] text-[#0077e6]" : ""}`} aria-hidden />
          {saved ? "Saved" : "Save"}
        </button>
        {!compact && (
          <>
            <button type="button" className={btn(has("LIKE"))} aria-pressed={has("LIKE")}
              disabled={send.isPending} onClick={() => send.mutate(has("LIKE") ? "CLEAR" : "LIKE")}>
              <ThumbsUp className="h-3.5 w-3.5" aria-hidden /> Like
            </button>
            <button type="button" className={btn(has("DISLIKE"))} aria-pressed={has("DISLIKE")}
              disabled={send.isPending} onClick={() => send.mutate(has("DISLIKE") ? "CLEAR" : "DISLIKE")}>
              <ThumbsDown className="h-3.5 w-3.5" aria-hidden /> Dislike
            </button>
            <button type="button" className={btn(has("RELEVANT"))} aria-pressed={has("RELEVANT")}
              disabled={send.isPending} onClick={() => send.mutate(has("RELEVANT") ? "CLEAR" : "RELEVANT")}>
              <Check className="h-3.5 w-3.5" aria-hidden /> Relevant
            </button>
          </>
        )}
        <button type="button" className={btn(has("NOT_INTERESTED"))} aria-pressed={has("NOT_INTERESTED")}
          disabled={send.isPending}
          onClick={() => send.mutate(has("NOT_INTERESTED") ? "CLEAR" : "NOT_INTERESTED")}>
          <XCircle className="h-3.5 w-3.5" aria-hidden /> Not interested
        </button>
      </div>
      {msg && <p className="mt-1.5 text-xs font-medium text-[#47617f]" role="status">{msg}</p>}
    </div>
  );
}

/* -------------------------------------------------------------------- card -- */

export function RatingText({ item }: { item: RecItem }) {
  const m = item.meta ?? {};
  if (m.rating == null) return <span className="text-[#5b7290]">No ratings yet</span>;
  return (
    <span className="inline-flex items-center gap-1">
      <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden />
      <strong className="text-[#0f2a44]">{m.rating.toFixed(1)}</strong>
      {m.rating_count != null && <span className="text-[#5b7290]">({m.rating_count})</span>}
    </span>
  );
}

function MetaChips({ item }: { item: RecItem }) {
  const m = item.meta ?? {};
  const chips: string[] = [];
  const price = priceText(item);
  if (price) chips.push(price);
  if (m.level) chips.push(pretty(m.level));
  if (m.difficulty) chips.push(pretty(m.difficulty));
  if (m.mode) chips.push(pretty(m.mode));
  if (m.duration_hours != null) chips.push(`${m.duration_hours} hrs`);
  if (m.experience_years != null) chips.push(`${m.experience_years} yrs experience`);
  if (m.subject) chips.push(m.subject);
  if (!chips.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Details">
      {chips.map((c) => (
        <li key={c} className="rounded-full bg-[#eff6ff] px-2.5 py-0.5 text-[11px] font-semibold text-[#0077e6]">{c}</li>
      ))}
    </ul>
  );
}

function ItemAvatar({ item, size = 52 }: { item: RecItem; size?: number }) {
  const kind = singularOf(item.kind);
  const Icon = KIND_CONFIG[`${kind}s` as KindPlural]?.icon ?? Sparkles;
  const initials = item.initials
    || item.title.split(" ").filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  if (kind === "teacher" || kind === "mentor") {
    return (
      <span aria-hidden style={{ width: size, height: size }}
        className="flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#0077ff] to-[#00c2ff] font-extrabold text-white shadow-[0_6px_16px_rgba(0,144,255,0.4)]">
        {initials || <Icon className="h-6 w-6" />}
      </span>
    );
  }
  return (
    <span aria-hidden style={{ width: size, height: size }}
      className="flex shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]">
      <Icon className="h-6 w-6" />
    </span>
  );
}

export function RecommendationCard({ item, extraAction }: {
  item: RecItem; extraAction?: React.ReactNode;
}) {
  const kind = singularOf(item.kind);
  const m = item.meta ?? {};
  return (
    <article className="sb-card sb-card-hover flex min-w-0 flex-col p-5">
      <div className="flex items-start gap-3">
        <ItemAvatar item={item} />
        <div className="min-w-40 flex-1">
          <p className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide text-[#5b7290]">
            {KIND_CONFIG[`${kind}s` as KindPlural]?.label ?? pretty(kind)}
            {m.is_sample && (
              <span className="rounded-full bg-amber-100 px-2 py-0.5 normal-case tracking-normal text-amber-900">
                Sample catalog</span>)}
            {m.verified && (
              <span className="inline-flex items-center gap-0.5 normal-case tracking-normal text-emerald-700">
                <BadgeCheck className="h-3.5 w-3.5" aria-hidden /> Verified</span>)}
          </p>
          <h3 className="mt-0.5 line-clamp-2 font-extrabold leading-snug text-[#0f2a44]">
            <Link href={detailHref(item)} className="transition hover:text-[#0077e6]">{item.title}</Link>
          </h3>
          {item.subtitle && <p className="line-clamp-1 text-sm text-[#5b7290]">{item.subtitle}</p>}
        </div>
        <MatchPill score={item.match_score} />
      </div>
      {item.description && (
        <p className="mt-3 line-clamp-3 text-sm leading-relaxed text-[#47617f]">{item.description}</p>)}
      <div className="mt-3"><MetaChips item={item} /></div>
      <p className="mt-2.5 text-sm"><RatingText item={item} /></p>
      {!!item.reasons?.length && (
        <p className="mt-2 flex items-start gap-1.5 text-xs font-medium text-emerald-800">
          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
          <span className="line-clamp-2">{item.reasons[0]}</span>
        </p>
      )}
      <div className="mt-auto pt-4">
        <FeedbackButtons item={item} compact />
        <div className="mt-3 flex flex-wrap gap-2">
          <Link href={detailHref(item)} className={`${primaryLinkCls} flex-1 px-4 py-2`}>
            <Eye className="h-4 w-4" aria-hidden />
            {kind === "teacher" || kind === "mentor" ? "View Profile" : "View Details"}
          </Link>
          {extraAction}
        </div>
      </div>
    </article>
  );
}

/* --------------------------------------------------------- express interest -- */

export function ExpressInterestButton({ item, className }: { item: RecItem; className?: string }) {
  const [open, setOpen] = useState(false);
  const [topic, setTopic] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => api<{ id: string; status: string }>(
      `/phase04/mentors/${encodeURIComponent(item.item_id)}/express-interest`,
      { method: "POST", body: JSON.stringify({ topic: topic.trim(), message: message.trim() }) }),
    onSuccess: (res) => {
      setDone(`Interest sent to ${item.title}. Status: ${pretty(res.status) || "Pending"}.`);
      setError(null);
    },
    onError: (e) => setError((e as Error).message || "Could not send your interest."),
  });
  return (
    <>
      <button type="button" onClick={() => { setOpen(true); setDone(null); setError(null); }}
        className={className ?? `${outlineLinkCls} px-4 py-2`}>
        <Heart className="h-4 w-4" aria-hidden /> Express Interest
      </button>
      {open && (
        <Modal title={`Express interest — ${item.title}`} onClose={() => setOpen(false)}>
          {done ? (
            <div className="space-y-4">
              <Notice tone="success">{done}</Notice>
              <Button onClick={() => setOpen(false)}>Done</Button>
            </div>
          ) : (
            <form className="space-y-4" onSubmit={(e) => {
              e.preventDefault();
              if (!topic.trim() || !message.trim()) {
                setError("Please add a topic and a short message.");
                return;
              }
              send.mutate();
            }}>
              <Field label="Topic">
                <Input value={topic} onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Guidance on choosing a research direction" required />
              </Field>
              <Field label="Message">
                <Textarea value={message} onChange={(e) => setMessage(e.target.value)}
                  rows={4} required
                  placeholder="Introduce yourself and what you hope to learn…" />
              </Field>
              {error && <Notice tone="error">{error}</Notice>}
              <div className="flex flex-wrap gap-2.5">
                <Button type="submit" disabled={send.isPending}>
                  {send.isPending
                    ? <><Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden /> Sending…</>
                    : "Send Interest"}
                </Button>
                <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              </div>
            </form>
          )}
        </Modal>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ filters -- */

interface FilterDef { key: string; label: string; options: { value: string; label: string }[] }

function FilterBar({ filters, values, onChange, search, onSearch, searchLabel }: {
  filters: FilterDef[]; values: Record<string, string>;
  onChange: (key: string, value: string) => void;
  search?: string; onSearch?: (v: string) => void; searchLabel?: string;
}) {
  const active = Object.values(values).some(Boolean) || !!search;
  return (
    <section aria-label="Filters" className="sb-card p-4 sm:p-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {onSearch && (
          <Field label={searchLabel ?? "Search"}>
            <span className="relative block">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5b7290]" aria-hidden />
              <Input type="search" value={search ?? ""} className="pl-9"
                placeholder="Search…" aria-label={searchLabel ?? "Search"}
                onChange={(e) => onSearch(e.target.value)} />
            </span>
          </Field>
        )}
        {filters.map((f) => (
          <Field key={f.key} label={f.label}>
            <Select value={values[f.key] ?? ""} aria-label={f.label}
              onChange={(e) => onChange(f.key, e.target.value)}>
              <option value="">All</option>
              {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </Select>
          </Field>
        ))}
      </div>
      {active && (
        <button type="button"
          onClick={() => { filters.forEach((f) => onChange(f.key, "")); onSearch?.(""); }}
          className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
          <RotateCcw className="h-4 w-4" aria-hidden /> Clear all filters
        </button>
      )}
    </section>
  );
}

const uniq = (vals: (string | null | undefined)[]) =>
  [...new Set(vals.filter((v): v is string => !!v?.trim()))].sort();
const opts = (vals: string[]) => vals.map((v) => ({ value: v, label: pretty(v) }));

function useFilterState(keys: string[]) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(search.trim()), 350);
    return () => clearTimeout(t);
  }, [search]);
  const keysKey = keys.join(",");
  const params = useMemo(() => {
    const p = new URLSearchParams();
    keysKey.split(",").forEach((k) => { if (values[k]) p.set(k, values[k]); });
    if (debounced) p.set("search", debounced);
    return p;
  }, [values, debounced, keysKey]);
  return {
    values, search, setSearch, params,
    onChange: (key: string, value: string) =>
      setValues((v) => ({ ...v, [key]: value })),
  };
}

function ListState({ q, emptyTitle, emptyBody, children }: {
  q: ReturnType<typeof useList>; emptyTitle: string; emptyBody: string;
  children: (items: RecItem[]) => React.ReactNode;
}) {
  if (q.isLoading) return <Skeletons label="Loading recommendations…" />;
  if (q.isError || !q.data) {
    return <ErrorState message={(q.error as Error)?.message ?? "Could not load recommendations."}
      onRetry={() => void q.refetch()} />;
  }
  return (
    <div className="space-y-5">
      {q.data.cold_start && <ColdStartBanner missing={q.data.missing} />}
      {q.data.items.length === 0
        ? <EmptyNote><strong className="text-[#0f2a44]">{emptyTitle}</strong> {emptyBody}</EmptyNote>
        : children(q.data.items)}
    </div>
  );
}

/* ------------------------------------------------------------- generic list -- */

export function RecommendationListPage({ kind }: { kind: Exclude<KindPlural, "teachers"> }) {
  const cfg = KIND_CONFIG[kind];
  const keys = kind === "mentors" ? ["expertise"] : ["subject", "level", "price"];
  const f = useFilterState(keys);
  const base = useList(kind, new URLSearchParams());
  const q = useList(kind, f.params);
  const baseItems = base.data?.items ?? [];
  const filters: FilterDef[] = kind === "mentors"
    ? [{
        key: "expertise", label: "Research Interest",
        options: opts(uniq(baseItems.flatMap((i) => [
          ...(i.meta?.research_interests ?? []), i.meta?.expertise,
        ]))),
      }]
    : [
        { key: "subject", label: "Subject", options: opts(uniq(baseItems.map((i) => i.meta?.subject ?? i.meta?.subjects?.[0]))) },
        { key: "level", label: "Level", options: opts(uniq(baseItems.map((i) => i.meta?.level ?? i.meta?.difficulty))) },
        { key: "price", label: "Price", options: [
          { value: "free", label: "Free" }, { value: "paid", label: "Paid" }] },
      ];
  return (
    <div className="space-y-5">
      <FilterBar filters={filters} values={f.values} onChange={f.onChange}
        search={f.search} onSearch={f.setSearch}
        searchLabel={kind === "mentors" ? "Search mentors" : `Search ${cfg.pluralLabel.toLowerCase()}`} />
      <ListState q={q} emptyTitle={`No ${cfg.pluralLabel.toLowerCase()} match yet.`}
        emptyBody="Try clearing a filter, or complete your profile so we can match you better.">
        {(items) => (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((item) => (
              <RecommendationCard key={`${item.kind}-${item.item_id}`} item={item}
                extraAction={kind === "mentors"
                  ? <ExpressInterestButton item={item} className={`${outlineLinkCls} px-4 py-2`} />
                  : undefined} />
            ))}
          </div>
        )}
      </ListState>
    </div>
  );
}

/* ----------------------------------------------------------------- teachers -- */

function AvailabilityModal({ item, onClose }: { item: RecItem; onClose: () => void }) {
  const slots = item.meta?.availability ?? [];
  return (
    <Modal title={`${item.title} — weekly availability`} onClose={onClose}>
      {item.meta?.availability_summary && (
        <p className="mb-3 flex items-center gap-2 text-sm font-medium text-[#47617f]">
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" aria-hidden />
          {item.meta.availability_summary}
        </p>
      )}
      {slots.length === 0
        ? <EmptyNote>This teacher has not published weekly availability slots yet.</EmptyNote>
        : (
          <ul className="divide-y divide-[#eff6ff]">
            {WEEKDAY_NAMES.map((day, idx) => {
              const daySlots = slots.filter((s) =>
                typeof s.weekday === "number" ? s.weekday === idx
                  : s.weekday.toLowerCase() === day.toLowerCase());
              return (
                <li key={day} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                  <span className="font-bold text-[#0f2a44]">{day}</span>
                  <span className={daySlots.length ? "font-medium text-[#47617f]" : "text-[#5b7290]"}>
                    {daySlots.length
                      ? daySlots.map((s) => `${s.start} – ${s.end}`).join(", ")
                      : "Not available"}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
    </Modal>
  );
}

function CompareModal({ items, onClose }: { items: RecItem[]; onClose: () => void }) {
  const rows: [string, (i: RecItem) => string][] = [
    ["Match", (i) => `${Math.round(pct(i.match_score))}% (${matchLabel(i.match_score)})`],
    ["Expertise", (i) => i.meta?.expertise ?? i.subtitle ?? "—"],
    ["Qualifications", (i) => i.meta?.qualifications ?? "—"],
    ["Experience", (i) => i.meta?.experience_years != null ? `${i.meta.experience_years} years` : "—"],
    ["Rating", (i) => i.meta?.rating != null
      ? `${i.meta.rating.toFixed(1)} (${i.meta.rating_count ?? 0} ratings)` : "No ratings yet"],
    ["Hourly price", (i) => priceText(i) ?? "Not listed"],
    ["Subjects", (i) => i.meta?.subjects?.join(", ") || i.meta?.subject || "—"],
    ["Mode", (i) => pretty(i.meta?.mode) || "—"],
    ["Availability", (i) => i.meta?.availability_summary ?? "Not published"],
    ["Verified", (i) => i.meta?.verified ? "Yes" : "—"],
    ["Why matched", (i) => i.reasons?.[0] ?? "—"],
  ];
  return (
    <Modal title="Compare teachers" onClose={onClose} wide>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[34rem] text-left text-sm">
          <thead>
            <tr className="border-b border-[#dce8f7]">
              <th scope="col" className="py-2 pr-3 text-[#5b7290]"> </th>
              {items.map((i) => (
                <th key={i.item_id} scope="col" className="px-3 py-2 font-extrabold text-[#0f2a44]">
                  <Link href={detailHref(i)} className="hover:text-[#0077e6]">{i.title}</Link>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, get]) => (
              <tr key={label} className="border-b border-[#eff6ff] align-top">
                <th scope="row" className="py-2.5 pr-3 font-semibold text-[#5b7290]">{label}</th>
                {items.map((i) => (
                  <td key={i.item_id} className="px-3 py-2.5 text-[#33475f]">{get(i)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Modal>
  );
}

export function TeachersPage() {
  const keys = ["subject", "expertise", "max_price", "min_experience", "min_rating", "availability", "mode"];
  const f = useFilterState(keys);
  const base = useList("teachers", new URLSearchParams());
  const q = useList("teachers", f.params);
  const baseItems = base.data?.items ?? [];
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [availItem, setAvailItem] = useState<RecItem | null>(null);
  const items = q.data?.items ?? [];
  const compareItems = items.filter((i) => compareIds.includes(i.item_id));
  const toggleCompare = (id: string) =>
    setCompareIds((ids) => ids.includes(id)
      ? ids.filter((x) => x !== id)
      : ids.length >= 3 ? ids : [...ids, id]);

  const filters: FilterDef[] = [
    { key: "subject", label: "Subject", options: opts(uniq(baseItems.flatMap((i) => [...(i.meta?.subjects ?? []), i.meta?.subject]))) },
    { key: "expertise", label: "Expertise", options: opts(uniq(baseItems.map((i) => i.meta?.expertise))) },
    { key: "max_price", label: "Price Range (max PKR/hr)", options: [1000, 2000, 3000, 5000, 10000].map((n) => ({ value: String(n), label: `Up to ${pkr(n)}/hr` })) },
    { key: "min_experience", label: "Experience", options: [1, 3, 5, 10].map((n) => ({ value: String(n), label: `${n}+ years` })) },
    { key: "min_rating", label: "Rating", options: [3, 4, 4.5].map((n) => ({ value: String(n), label: `${n}+ stars` })) },
    { key: "availability", label: "Availability", options: [
      { value: "weekday", label: "Weekdays" }, { value: "weekend", label: "Weekends" },
      { value: "evening", label: "Evenings" }] },
    { key: "mode", label: "Mode", options: [
      { value: "ONLINE", label: "Online" }, { value: "PHYSICAL", label: "Physical" },
      { value: "HYBRID", label: "Hybrid" }] },
  ];

  return (
    <div className="space-y-5">
      <FilterBar filters={filters} values={f.values} onChange={f.onChange}
        search={f.search} onSearch={f.setSearch} searchLabel="Search teachers" />
      {compareIds.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#00c2ff]/50 bg-[#eff8ff] px-4 py-3">
          <p className="text-sm font-semibold text-[#062a6e]">
            {compareIds.length} of 3 teachers selected for comparison
            {compareIds.length < 2 && " — pick at least one more."}
          </p>
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setCompareIds([])}>Clear</Button>
            <Button disabled={compareItems.length < 2} onClick={() => setCompareOpen(true)}>
              Compare Teachers
            </Button>
          </div>
        </div>
      )}
      <ListState q={q} emptyTitle="No teachers match these filters yet."
        emptyBody="Try widening the price or experience range, or clear the filters.">
        {(list) => (
          <ul className="space-y-4">
            {list.map((item) => {
              const m = item.meta ?? {};
              const checked = compareIds.includes(item.item_id);
              return (
                <li key={item.item_id} className="sb-card sb-card-hover p-5">
                  <div className="flex flex-wrap items-start gap-4">
                    <ItemAvatar item={item} size={60} />
                    <div className="min-w-0 flex-1 basis-64">
                      <h3 className="flex flex-wrap items-center gap-2 font-extrabold text-[#0f2a44]">
                        <Link href={detailHref(item)} className="hover:text-[#0077e6]">{item.title}</Link>
                        {m.verified && (
                          <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-emerald-700">
                            <BadgeCheck className="h-4 w-4" aria-hidden /> Verified</span>)}
                        {m.is_sample && (
                          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                            Sample catalog</span>)}
                      </h3>
                      {(m.expertise || item.subtitle) && (
                        <p className="text-sm font-medium text-[#0077e6]">{m.expertise ?? item.subtitle}</p>)}
                      {m.qualifications && <p className="mt-0.5 text-sm text-[#5b7290]">{m.qualifications}</p>}
                      <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-[#47617f]">
                        {m.experience_years != null && <span>{m.experience_years} years experience</span>}
                        <RatingText item={item} />
                        {m.mode && <span>{pretty(m.mode)}</span>}
                      </p>
                      {!!m.subjects?.length && (
                        <ul className="mt-2 flex flex-wrap gap-1.5">
                          {m.subjects.map((s) => (
                            <li key={s} className="rounded-full bg-[#eff6ff] px-2.5 py-0.5 text-[11px] font-semibold text-[#0077e6]">{s}</li>
                          ))}
                        </ul>
                      )}
                      <p className="mt-2 flex items-center gap-2 text-sm text-[#47617f]">
                        <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-full ${m.availability_summary ? "bg-emerald-500" : "bg-slate-300"}`} />
                        {m.availability_summary ?? "Availability not published yet"}
                        <button type="button" onClick={() => setAvailItem(item)}
                          className="font-semibold text-[#0077e6] hover:underline">
                          View Availability
                        </button>
                      </p>
                      {!!item.reasons?.length && (
                        <p className="mt-2 flex items-start gap-1.5 text-xs font-medium text-emerald-800">
                          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                          {item.reasons[0]}
                        </p>
                      )}
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-2">
                      <MatchPill score={item.match_score} />
                      <p className="text-lg font-extrabold text-[#0f2a44]">
                        {priceText(item) ?? "Price not listed"}
                      </p>
                      <label className={`flex items-center gap-2 text-xs font-semibold ${!checked && compareIds.length >= 3 ? "text-slate-400" : "text-[#47617f]"}`}>
                        <input type="checkbox" checked={checked}
                          disabled={!checked && compareIds.length >= 3}
                          onChange={() => toggleCompare(item.item_id)}
                          className="h-4 w-4 accent-[#0077e6]"
                          aria-label={`Compare ${item.title}`} />
                        Compare
                      </label>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#eff6ff] pt-4">
                    <FeedbackButtons item={item} compact />
                    <Link href={detailHref(item)} className={primaryLinkCls}>
                      <Eye className="h-4 w-4" aria-hidden /> View Profile
                    </Link>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </ListState>
      {availItem && <AvailabilityModal item={availItem} onClose={() => setAvailItem(null)} />}
      {compareOpen && compareItems.length >= 2 && (
        <CompareModal items={compareItems} onClose={() => setCompareOpen(false)} />)}
    </div>
  );
}

/* ----------------------------------------------------------------- overview -- */

function ProfileRing({ percent }: { percent: number }) {
  const p = pct(percent);
  const size = 96; const r = (size - 14) / 2; const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img"
      aria-label={`Profile ${Math.round(p)}% complete`}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth={9} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#00c2ff" strokeWidth={9}
          strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c - (p / 100) * c}
          className="transition-all motion-reduce:transition-none" />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-lg font-extrabold text-white">
        {Math.round(p)}%
      </span>
    </div>
  );
}

const QUICK_ACTIONS: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/student/recommendations", label: "Explore Recommendations", icon: Sparkles },
  { href: "/student/learning-path", label: "View Learning Path", icon: Route },
  { href: "/student/recommendations/teachers", label: "Find a Teacher", icon: UserRound },
  { href: "/student/recommendations/mentors", label: "Explore Mentors", icon: Users },
  { href: "/student/recommendations/resources", label: "Discover Resources", icon: Compass },
];

export function QuickActions() {
  return (
    <nav aria-label="Quick actions" className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-5">
      {QUICK_ACTIONS.map(({ href, label, icon: Icon }) => (
        <Link key={label} href={href}
          className="rounded-2xl border border-[#dce8f7] bg-white px-3 py-3.5 text-center text-xs font-bold text-[#062a6e] shadow-sm transition hover:border-[#00c2ff] hover:shadow-[0_0_14px_rgba(0,194,255,0.3)] motion-reduce:transition-none">
          <Icon className="mx-auto mb-1.5 h-6 w-6 text-[#0077e6]" aria-hidden />{label}
        </Link>
      ))}
    </nav>
  );
}

export function LearningPathStrip({ path }: { path: LearningPath | null }) {
  if (!path) {
    return (
      <SectionCard title="Your Learning Path"
        subtitle="A step-by-step roadmap built from your goal and skill gaps.">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <EmptyNote>You do not have a learning path yet. Generate one from your
            goal and we will sequence the topics for you.</EmptyNote>
          <Link href="/student/learning-path" className={primaryLinkCls}>
            <Route className="h-4 w-4" aria-hidden /> Generate Learning Path
          </Link>
        </div>
      </SectionCard>
    );
  }
  return (
    <SectionCard title="Your Learning Path" subtitle={path.goal}
      action={<Link href="/student/learning-path"
        className="inline-flex items-center gap-1 text-sm font-semibold text-[#0077e6] hover:underline">
        Open Path <ArrowRight className="h-4 w-4" aria-hidden /></Link>}>
      <div className="grid items-center gap-4 md:grid-cols-3">
        <ProgressBar percent={path.progress_percent}
          label={`${path.completed_count} of ${path.total_count} milestones complete`} />
        <p className="text-sm text-[#47617f]">
          <span className="font-bold text-[#0f2a44]">Next topic:</span>{" "}
          {path.next_topic ? path.next_topic.topic : "All milestones complete — well done!"}
        </p>
        <p className="flex items-center gap-2 text-sm text-[#47617f]">
          <Clock className="h-4 w-4 text-[#0077e6]" aria-hidden />
          Weekly target: {path.weekly_hours != null ? `${path.weekly_hours} hrs/week` : "not set"}
          {path.estimated_weeks != null && <> · about {path.estimated_weeks} weeks total</>}
        </p>
      </div>
    </SectionCard>
  );
}

export function RecommendationsOverview() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const q = useOverview();
  const [msg, setMsg] = useState<{ tone: "info" | "error" | "success"; text: string } | null>(null);
  const regenerate = useMutation({
    mutationFn: (alternatives: boolean) => api<Overview | { ok: boolean }>("/phase04/regenerate", {
      method: "POST", body: JSON.stringify({ alternatives }),
    }),
    onSuccess: (res, alternatives) => {
      if (res && "recommendations" in res) {
        qc.setQueryData(["phase04-overview"], res);
      } else {
        invalidatePhase04(qc);
      }
      setMsg({ tone: "success", text: alternatives
        ? "Here are some alternative recommendations to explore."
        : "Your recommendations have been refreshed." });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 429) {
        setMsg({ tone: "error", text: "Please wait a moment before regenerating." });
      } else {
        setMsg({ tone: "error", text: (e as Error).message || "Could not regenerate recommendations." });
      }
    },
  });

  if (q.isLoading) return <Skeletons label="Loading your personalized recommendations…" />;
  if (q.isError || !q.data) {
    return <ErrorState message={(q.error as Error)?.message ?? "Could not load your recommendations."}
      onRetry={() => void q.refetch()} />;
  }
  const d = q.data;
  const p = d.profile;
  const firstName = user?.full_name?.split(" ")[0];
  const anyRecs = PLURALS.some((k) => d.recommendations[k]?.length);

  return (
    <div className="space-y-6">
      <section aria-label="Welcome"
        className="sb-navy-bg relative overflow-hidden rounded-3xl p-6 text-white shadow-[0_18px_40px_rgba(4,42,110,0.35)] sm:p-8">
        <div className="flex flex-wrap items-center gap-6">
          <div className="min-w-0 flex-1 basis-72">
            <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-[#38bdf8]">
              <Sparkles className="h-4 w-4" aria-hidden /> Personalized for you
            </p>
            <h2 className="mt-2 text-2xl font-extrabold sm:text-3xl">
              {firstName ? `Welcome back, ${firstName}!` : "Welcome back!"}
            </h2>
            <p className="mt-2 max-w-xl text-sm leading-relaxed text-blue-100">
              Teachers, courses, mentors and resources ranked against your skills,
              goals, budget and availability.
              {d.generated_at && <> Last generated {new Date(d.generated_at).toLocaleString()}.</>}
            </p>
            {!!p.goals?.length && (
              <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Your goals">
                {p.goals.map((g) => (
                  <li key={g} className="rounded-full bg-white/15 px-2.5 py-1 text-xs font-semibold">{g}</li>
                ))}
              </ul>
            )}
            <div className="mt-5 flex flex-wrap gap-2.5">
              <Link href="/student/profile"
                className="inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-bold text-[#062a6e] transition hover:shadow-[0_0_18px_rgba(255,255,255,0.6)]">
                Update Profile
              </Link>
              <button type="button" disabled={regenerate.isPending}
                onClick={() => regenerate.mutate(false)}
                className="sb-btn-outline inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60">
                {regenerate.isPending
                  ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />
                  : <RefreshCw className="h-4 w-4" aria-hidden />}
                Regenerate
              </button>
              <button type="button" disabled={regenerate.isPending}
                onClick={() => regenerate.mutate(true)}
                className="sb-btn-outline inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60">
                <Shuffle className="h-4 w-4" aria-hidden /> Request Alternatives
              </button>
            </div>
          </div>
          <div className="flex flex-col items-center gap-1 text-center">
            <ProfileRing percent={p.completeness} />
            <p className="text-sm font-semibold">Profile complete</p>
            <p className="max-w-40 text-xs text-blue-100">
              A fuller profile means sharper matches.</p>
          </div>
        </div>
      </section>

      {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
      {p.cold_start && <ColdStartBanner missing={p.missing} />}

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Current Level" icon={GraduationCap}
          value={p.skill_level ? pretty(p.skill_level) : "Not assessed yet"}
          sub={p.skill_level ? "From your latest assessment" : "Take the adaptive assessment"}
          href="/student/assessment" />
        <StatCard label="Latest Score" icon={Sparkles} tone="amber"
          value={p.latest_score != null ? `${Math.round(pct(p.latest_score))}%` : "—"}
          sub={p.latest_score != null ? "Adaptive assessment score" : "No assessment score yet"}
          href="/student/assessment/results" />
        <StatCard label="Learning Path" icon={Route} tone="green"
          value={d.learning_path
            ? `${Math.round(pct(d.learning_path.progress_percent))}% complete`
            : "Not generated"}
          sub={d.learning_path?.next_topic
            ? `Next: ${d.learning_path.next_topic.topic}`
            : d.learning_path ? "All milestones complete" : "Generate your roadmap"}
          href="/student/learning-path" />
      </div>

      {(!!p.strong_areas?.length || !!p.weak_areas?.length) && (
        <div className="grid gap-4 md:grid-cols-2">
          {!!p.strong_areas?.length && (
            <p className="rounded-2xl bg-emerald-50 px-4 py-3 text-sm text-[#33475f]">
              <strong className="text-emerald-800">Strong areas:</strong> {p.strong_areas.join(", ")}
            </p>)}
          {!!p.weak_areas?.length && (
            <p className="rounded-2xl bg-amber-50 px-4 py-3 text-sm text-[#33475f]">
              <strong className="text-amber-800">Focus areas:</strong> {p.weak_areas.join(", ")}
            </p>)}
        </div>
      )}

      <section aria-label="Your personalized recommendations" className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-xl font-extrabold text-[#0f2a44]">Your Personalized Recommendations</h2>
            <p className="text-sm text-[#5b7290]">
              Ranked for your profile. Save the ones you like; dismiss the rest to tune future matches.
            </p>
          </div>
          <Link href="/student/recommendations/saved"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
            <Bookmark className="h-4 w-4" aria-hidden /> Saved Items
          </Link>
        </div>
        {!anyRecs && (
          <EmptyNote>No recommendations could be generated yet. Complete your
            onboarding, assessment and preferences, then regenerate.</EmptyNote>
        )}
        {PLURALS.map((kind) => {
          const items = d.recommendations[kind] ?? [];
          if (!items.length) return null;
          const cfg = KIND_CONFIG[kind];
          return (
            <div key={kind}>
              <div className="mb-3 flex items-center justify-between gap-3">
                <h3 className="flex items-center gap-2 font-extrabold text-[#0f2a44]">
                  <cfg.icon className="h-5 w-5 text-[#0077e6]" aria-hidden />
                  Recommended {cfg.pluralLabel}
                </h3>
                <Link href={cfg.href}
                  className="inline-flex items-center gap-1 text-sm font-semibold text-[#0077e6] hover:underline">
                  View All {cfg.pluralLabel} <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
              </div>
              <div className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-4">
                {items.map((item) => (
                  <RecommendationCard key={`${item.kind}-${item.item_id}`} item={item}
                    extraAction={kind === "mentors"
                      ? <ExpressInterestButton item={item} className={`${outlineLinkCls} px-4 py-2`} />
                      : undefined} />
                ))}
              </div>
            </div>
          );
        })}
      </section>

      <LearningPathStrip path={d.learning_path} />
      <QuickActions />
      <MethodologyNote methodology={d.methodology} />
    </div>
  );
}

/* -------------------------------------------------------------------- saved -- */

export function SavedPage() {
  const q = useQuery({
    queryKey: ["phase04-saved"],
    queryFn: () => api<{ items: RecItem[] }>("/phase04/saved"),
    retry: 1,
  });
  if (q.isLoading) return <Skeletons label="Loading your saved items…" />;
  if (q.isError || !q.data) {
    return <ErrorState message={(q.error as Error)?.message ?? "Could not load saved items."}
      onRetry={() => void q.refetch()} />;
  }
  if (!q.data.items.length) {
    return (
      <div className="space-y-4">
        <EmptyNote>You have not saved anything yet. Tap <strong>Save</strong> on any
          teacher, course, mentor or resource and it will appear here.</EmptyNote>
        <Link href="/student/recommendations" className={primaryLinkCls}>
          <Sparkles className="h-4 w-4" aria-hidden /> Explore Recommendations
        </Link>
      </div>
    );
  }
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {q.data.items.map((item) => (
        <RecommendationCard key={`${item.kind}-${item.item_id}`} item={item}
          extraAction={singularOf(item.kind) === "mentor"
            ? <ExpressInterestButton item={item} className={`${outlineLinkCls} px-4 py-2`} />
            : undefined} />
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------- detail -- */

export function RecommendationDetail({ kind, id }: { kind: string; id: string }) {
  const singular = singularOf(kind);
  const q = useQuery({
    queryKey: ["phase04-detail", singular, id],
    queryFn: () => api<RecItem>(
      `/phase04/detail/${singular}/${encodeURIComponent(id)}`),
    retry: 1,
  });
  const overview = useOverview();
  if (q.isLoading) return <Skeletons count={2} label="Loading recommendation details…" />;
  if (q.isError || !q.data) {
    return (
      <div className="space-y-4">
        <ErrorState message={(q.error as Error)?.message ?? "Could not load this recommendation."}
          onRetry={() => void q.refetch()} />
        <Link href="/student/recommendations" className={outlineLinkCls}>Back to Recommendations</Link>
      </div>
    );
  }
  const item = q.data;
  const m = item.meta ?? {};
  const cfg = KIND_CONFIG[`${singular}s` as KindPlural];
  const price = priceText(item);
  const chips = [
    m.level && pretty(m.level), m.difficulty && pretty(m.difficulty),
    m.mode && pretty(m.mode),
    m.duration_hours != null && `${m.duration_hours} hours`,
    price, m.subject,
    m.experience_years != null && `${m.experience_years} years experience`,
  ].filter((c): c is string => !!c);
  const providerLine = [m.provider, m.institution, m.source].filter(Boolean).join(" · ");

  return (
    <div className="space-y-6">
      <Link href={cfg?.href ?? "/student/recommendations"}
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
        ← Back to {cfg?.pluralLabel ?? "Recommendations"}
      </Link>

      <section aria-label={item.title} className="sb-card overflow-hidden">
        <div className="sb-navy-bg p-6 text-white sm:p-8">
          <div className="flex flex-wrap items-start gap-5">
            <ItemAvatar item={item} size={72} />
            <div className="min-w-0 flex-1 basis-64">
              <p className="flex flex-wrap items-center gap-2 text-xs font-bold uppercase tracking-widest text-[#38bdf8]">
                {cfg?.label ?? pretty(singular)}
                {m.is_sample && (
                  <span className="rounded-full bg-amber-400 px-2 py-0.5 normal-case tracking-normal text-amber-950">
                    Sample catalog</span>)}
                {m.verified && (
                  <span className="inline-flex items-center gap-1 normal-case tracking-normal text-emerald-300">
                    <BadgeCheck className="h-4 w-4" aria-hidden /> Verified</span>)}
              </p>
              <h2 className="mt-1.5 text-2xl font-extrabold leading-tight sm:text-3xl">{item.title}</h2>
              {item.subtitle && <p className="mt-1 text-blue-100">{item.subtitle}</p>}
              {providerLine && <p className="mt-1 text-sm text-blue-200">{providerLine}</p>}
              <p className="mt-2 text-sm"><RatingText item={item} /></p>
              {!!chips.length && (
                <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Key details">
                  {chips.map((c) => (
                    <li key={c} className="rounded-full bg-white/15 px-2.5 py-1 text-xs font-semibold">{c}</li>
                  ))}
                </ul>
              )}
            </div>
            <div className="rounded-3xl bg-white p-4 shadow-lg">
              <MatchRing score={item.match_score} />
            </div>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 p-5 sm:p-6">
          <FeedbackButtons item={item} />
          <div className="flex flex-wrap items-center gap-2.5">
            {singular === "mentor" && (
              <ExpressInterestButton item={item} className={primaryLinkCls} />)}
            {singular === "teacher" && (m.view_url ? (
              <a href={m.view_url} target={m.view_url.startsWith("http") ? "_blank" : undefined}
                rel="noreferrer" className={primaryLinkCls}>
                View Profile {m.view_url.startsWith("http") && <ExternalLink className="h-4 w-4" aria-hidden />}
              </a>
            ) : (
              <span className="text-sm text-[#5b7290]">
                Full profile page is not available for this teacher yet.
              </span>
            ))}
            {(singular === "course" || singular === "resource") && (
              m.is_sample || !m.view_url ? (
                <span className="flex flex-col items-end gap-1">
                  <button type="button" disabled
                    className="inline-flex cursor-not-allowed items-center gap-2 rounded-full bg-slate-200 px-5 py-2.5 text-sm font-semibold text-slate-500">
                    {singular === "course" ? "View Course" : "View Resource"}
                  </button>
                  <span className="text-xs font-medium text-amber-800">
                    {m.is_sample
                      ? "Sample catalog item - no external enrolment"
                      : "No external link is available for this item yet."}
                  </span>
                </span>
              ) : (
                <a href={m.view_url} target={m.view_url.startsWith("http") ? "_blank" : undefined}
                  rel="noreferrer" className={primaryLinkCls}>
                  {singular === "course" ? "View Course" : "View Resource"}
                  {m.view_url.startsWith("http") && <ExternalLink className="h-4 w-4" aria-hidden />}
                </a>
              )
            )}
          </div>
        </div>
      </section>

      <div className="grid items-start gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          {item.description && (
            <SectionCard title={`About this ${cfg?.label.toLowerCase() ?? "item"}`}>
              <p className="whitespace-pre-line text-sm leading-relaxed text-[#47617f]">
                {item.description}</p>
              {(m.qualifications || m.expertise) && (
                <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
                  {m.expertise && (
                    <div><dt className="font-bold text-[#0f2a44]">Expertise</dt>
                      <dd className="text-[#47617f]">{m.expertise}</dd></div>)}
                  {m.qualifications && (
                    <div><dt className="font-bold text-[#0f2a44]">Qualifications</dt>
                      <dd className="text-[#47617f]">{m.qualifications}</dd></div>)}
                </dl>
              )}
            </SectionCard>
          )}
          {!!item.reasons?.length && (
            <SectionCard title="Why this recommendation"
              subtitle="Based on your skills, goals and preferences.">
              <ul className="space-y-2.5">
                {item.reasons.map((r) => (
                  <li key={r} className="flex items-start gap-2.5 text-sm text-[#33475f]">
                    <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" aria-hidden />
                    {r}
                  </li>
                ))}
              </ul>
            </SectionCard>
          )}
          {!!m.overview?.length && (
            <SectionCard title="Overview">
              <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-[#47617f]">
                {m.overview.map((o) => <li key={o}>{o}</li>)}
              </ul>
            </SectionCard>
          )}
          {!!m.availability?.length && (
            <SectionCard title="Weekly availability"
              subtitle={m.availability_summary ?? undefined}>
              <ul className="divide-y divide-[#eff6ff] text-sm">
                {WEEKDAY_NAMES.map((day, idx) => {
                  const slots = (m.availability ?? []).filter((s) =>
                    typeof s.weekday === "number" ? s.weekday === idx
                      : s.weekday.toLowerCase() === day.toLowerCase());
                  return (
                    <li key={day} className="flex flex-wrap justify-between gap-2 py-2">
                      <span className="font-bold text-[#0f2a44]">{day}</span>
                      <span className="text-[#47617f]">
                        {slots.length ? slots.map((s) => `${s.start} – ${s.end}`).join(", ") : "Not available"}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </SectionCard>
          )}
        </div>
        <div className="space-y-6 lg:col-span-2">
          <SectionCard title="Match analysis">
            <ScoreBreakdown breakdown={item.breakdown}
              methodology={overview.data?.methodology} />
          </SectionCard>
          {(!!m.subjects?.length || !!m.required_skills?.length || !!m.research_interests?.length) && (
            <SectionCard title="Topics & skills">
              <div className="space-y-3 text-sm">
                {!!m.subjects?.length && (
                  <p><strong className="text-[#0f2a44]">Subjects:</strong>{" "}
                    <span className="text-[#47617f]">{m.subjects.join(", ")}</span></p>)}
                {!!m.required_skills?.length && (
                  <p><strong className="text-[#0f2a44]">Required skills:</strong>{" "}
                    <span className="text-[#47617f]">{m.required_skills.join(", ")}</span></p>)}
                {!!m.research_interests?.length && (
                  <p><strong className="text-[#0f2a44]">Research interests:</strong>{" "}
                    <span className="text-[#47617f]">{m.research_interests.join(", ")}</span></p>)}
              </div>
            </SectionCard>
          )}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------ learning path -- */

export const LEARNING_GOALS = [
  "Become a Software Developer",
  "Master Web Development",
  "Learn Data Science & AI",
  "Improve Programming Fundamentals",
  "Prepare for Exams",
  "Build a Career in Cybersecurity",
  "Learn Mobile App Development",
  "Prepare for Research & Higher Studies",
];

interface LearningPathResponse { path: LearningPath | null; suggested_goal?: string | null }

const STATUS_META: Record<Milestone["status"], { label: string; cls: string }> = {
  COMPLETED: { label: "Completed", cls: "bg-emerald-100 text-emerald-800" },
  IN_PROGRESS: { label: "In Progress", cls: "bg-[#e3f2ff] text-[#0077e6]" },
  PENDING: { label: "Pending", cls: "bg-slate-100 text-slate-700" },
  SKIPPED: { label: "Skipped", cls: "bg-amber-100 text-amber-900" },
};

export function LearningPathPage() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["phase04-learning-path"],
    queryFn: () => api<LearningPathResponse>("/phase04/learning-path"),
    retry: 1,
  });
  const [goal, setGoal] = useState("");
  const [msg, setMsg] = useState<{ tone: "info" | "error" | "success"; text: string } | null>(null);
  const [downloading, setDownloading] = useState(false);

  const suggested = q.data?.suggested_goal ?? "";
  const goalOptions = useMemo(() => {
    const base = [...LEARNING_GOALS];
    if (suggested && !base.includes(suggested)) base.unshift(suggested);
    const current = q.data?.path?.goal;
    if (current && !base.includes(current)) base.unshift(current);
    return base;
  }, [suggested, q.data?.path?.goal]);
  const selectedGoal = goal || q.data?.path?.goal || suggested || LEARNING_GOALS[0];

  const applyPath = (path: LearningPath) => {
    qc.setQueryData<LearningPathResponse>(["phase04-learning-path"], (prev) => ({
      path, suggested_goal: prev?.suggested_goal ?? suggested,
    }));
    void qc.invalidateQueries({ queryKey: ["phase04-overview"] });
  };
  const generate = useMutation({
    mutationFn: () => api<LearningPath>("/phase04/learning-path/generate", {
      method: "POST", body: JSON.stringify({ goal: selectedGoal }),
    }),
    onSuccess: (path) => {
      applyPath(path);
      setMsg({ tone: "success", text: `Learning path generated for “${path.goal}”.` });
    },
    onError: (e) => setMsg({ tone: "error",
      text: (e as Error).message || "Could not generate your learning path." }),
  });
  const updateMilestone = useMutation({
    mutationFn: ({ id, status }: { id: string; status: Milestone["status"] }) =>
      api<LearningPath>(`/phase04/learning-path/milestones/${encodeURIComponent(id)}`, {
        method: "PATCH", body: JSON.stringify({ status }),
      }),
    onSuccess: applyPath,
    onError: (e) => setMsg({ tone: "error",
      text: (e as Error).message || "Could not update that milestone." }),
  });

  const download = async () => {
    setDownloading(true);
    setMsg(null);
    try {
      const token = getToken();
      const res = await fetch(`${API_URL}/phase04/learning-path/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        credentials: "include",
      });
      if (!res.ok) throw new Error(`Download failed (${res.status}). Please try again.`);
      const blob = await res.blob();
      const disposition = res.headers.get("content-disposition") ?? "";
      const name = /filename="?([^";]+)"?/.exec(disposition)?.[1] ?? "learning-path.md";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      setMsg({ tone: "success", text: "Your learning plan download has started." });
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message || "Download failed. Please try again." });
    } finally {
      setDownloading(false);
    }
  };

  if (q.isLoading) return <Skeletons count={2} label="Loading your learning path…" />;
  if (q.isError || !q.data) {
    return <ErrorState message={(q.error as Error)?.message ?? "Could not load your learning path."}
      onRetry={() => void q.refetch()} />;
  }
  const path = q.data.path;

  const goalPicker = (buttonLabel: string) => (
    <div className="flex flex-wrap items-end gap-3">
      <div className="min-w-56 flex-1">
        <Field label="Learning goal">
          <Select value={selectedGoal} aria-label="Learning goal"
            onChange={(e) => setGoal(e.target.value)}>
            {goalOptions.map((g) => <option key={g} value={g}>{g}</option>)}
          </Select>
        </Field>
      </div>
      <Button disabled={generate.isPending} onClick={() => generate.mutate()}>
        {generate.isPending
          ? <><Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden /> Generating…</>
          : <><Route className="h-4 w-4" aria-hidden /> {buttonLabel}</>}
      </Button>
    </div>
  );

  if (!path) {
    return (
      <div className="space-y-5">
        {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        <SectionCard title="Generate your learning path"
          subtitle="Pick a goal and we will sequence milestones around your current skills and weekly hours.">
          <div className="space-y-4">
            <EmptyNote>You do not have a learning path yet.
              {suggested && <> Based on your profile, we suggest starting with
                <strong className="text-[#0f2a44]"> {suggested}</strong>.</>}</EmptyNote>
            {goalPicker("Generate Learning Path")}
          </div>
        </SectionCard>
        <QuickActions />
      </div>
    );
  }

  const milestones = [...path.milestones].sort((a, b) => a.sort_order - b.sort_order);
  const next = path.next_topic
    ?? milestones.find((m) => m.status === "IN_PROGRESS" || m.status === "PENDING")
    ?? null;

  return (
    <div className="space-y-6">
      {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}

      <section aria-label="Learning path summary" className="sb-card p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-[#0077e6]">
              <Route className="h-4 w-4" aria-hidden /> Learning Path
              {path.version != null && <span className="normal-case tracking-normal text-[#5b7290]">v{path.version}</span>}
            </p>
            <h2 className="mt-1 text-2xl font-extrabold text-[#0f2a44]">{path.goal}</h2>
            <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-[#5b7290]">
              {path.estimated_weeks != null && (
                <span className="inline-flex items-center gap-1.5">
                  <CalendarClock className="h-4 w-4 text-[#0077e6]" aria-hidden />
                  Estimated time: {path.estimated_weeks} weeks</span>)}
              {path.weekly_hours != null && (
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="h-4 w-4 text-[#0077e6]" aria-hidden />
                  Study {path.weekly_hours} hrs/week</span>)}
              {path.total_hours != null && <span>{path.total_hours} total hours</span>}
              {path.remaining_hours != null && <span>{path.remaining_hours} hours remaining</span>}
            </p>
          </div>
          <button type="button" onClick={() => void download()} disabled={downloading}
            className={`${primaryLinkCls} disabled:opacity-60`}>
            {downloading
              ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />
              : <Download className="h-4 w-4" aria-hidden />}
            Download Plan
          </button>
        </div>
        <div className="mt-5 grid items-center gap-5 md:grid-cols-[auto_1fr]">
          <MatchRing score={path.progress_percent} size={96} label="Path progress" sub={`${path.completed_count} of ${path.total_count} milestones`} />
          <div className="space-y-3">
            <ProgressBar percent={path.progress_percent}
              label={`Milestones: ${path.completed_count} of ${path.total_count} complete`} />
            {next ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#00c2ff]/50 bg-[#eff8ff] px-4 py-3">
                <p className="text-sm text-[#33475f]">
                  <span className="font-extrabold text-[#0f2a44]">Next topic:</span> {next.topic}
                  {next.estimated_hours != null && <> · about {next.estimated_hours} hrs</>}
                </p>
                <a href={`#milestone-${next.id}`} className={primaryLinkCls}>
                  <Play className="h-4 w-4" aria-hidden /> Continue Learning
                </a>
              </div>
            ) : (
              <Notice tone="success">Every milestone is complete or skipped — regenerate
                the path with a new goal whenever you are ready for the next stage.</Notice>
            )}
          </div>
        </div>
      </section>

      <SectionCard title="Milestones"
        subtitle="Start, complete or skip topics as you go — your progress updates everywhere.">
        {milestones.length === 0
          ? <EmptyNote>This path has no milestones yet. Regenerate it to build the sequence.</EmptyNote>
          : (
            <ol className="relative space-y-4 before:absolute before:bottom-3 before:left-[1.15rem] before:top-3 before:w-0.5 before:bg-[#dce8f7]"
              aria-label="Learning path milestones">
              {milestones.map((m, i) => {
                const meta = STATUS_META[m.status];
                const busy = updateMilestone.isPending
                  && updateMilestone.variables?.id === m.id;
                return (
                  <li key={m.id} id={`milestone-${m.id}`}
                    className="relative scroll-mt-28 pl-14">
                    <span aria-hidden
                      className={`absolute left-0 top-1 z-10 flex h-9 w-9 items-center justify-center rounded-full text-sm font-extrabold shadow-sm ${
                        m.status === "COMPLETED" ? "bg-emerald-500 text-white"
                        : m.status === "IN_PROGRESS"
                          ? "bg-gradient-to-br from-[#0077ff] to-[#00c2ff] text-white shadow-[0_0_14px_rgba(0,150,255,0.5)]"
                        : m.status === "SKIPPED" ? "bg-amber-200 text-amber-900"
                        : "border border-[#c9def7] bg-white text-[#5b7290]"}`}>
                      {m.status === "COMPLETED"
                        ? <Check className="h-5 w-5" />
                        : m.status === "SKIPPED" ? <X className="h-4 w-4" /> : i + 1}
                    </span>
                    <article className={`rounded-2xl border p-4 sm:p-5 ${
                      next?.id === m.id
                        ? "border-[#00c2ff]/70 bg-[#f5fbff] shadow-[0_0_16px_rgba(0,194,255,0.25)]"
                        : "border-[#dce8f7] bg-white"}`}>
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <h3 className="font-extrabold text-[#0f2a44]">{m.topic}</h3>
                        <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${meta.cls}`}>
                          {meta.label}</span>
                      </div>
                      {m.description && (
                        <p className="mt-1 text-sm leading-relaxed text-[#47617f]">{m.description}</p>)}
                      <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs font-medium text-[#5b7290]">
                        {m.category && <span>{pretty(m.category)}</span>}
                        {m.priority && <span>{pretty(m.priority)} priority</span>}
                        {m.estimated_hours != null && <span>About {m.estimated_hours} hrs</span>}
                        {!!m.prerequisites?.length && (
                          <span>Prerequisites: {m.prerequisites.join(", ")}</span>)}
                      </p>
                      {m.status === "SKIPPED" && m.skip_reason && (
                        <p className="mt-2 rounded-xl bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
                          Skipped: {m.skip_reason}</p>)}
                      {!!m.resources?.length && (
                        <div className="mt-3">
                          <p className="text-xs font-bold uppercase tracking-wide text-[#5b7290]">
                            Suggested resources</p>
                          <ul className="mt-1.5 flex flex-wrap gap-1.5">
                            {m.resources.map((r) => (
                              <li key={r.id}>
                                <Link href="/student/recommendations/resources"
                                  className="inline-flex items-center gap-1 rounded-full bg-[#eff6ff] px-2.5 py-1 text-xs font-semibold text-[#0077e6] transition hover:bg-[#e3f2ff]">
                                  <BookOpen className="h-3.5 w-3.5" aria-hidden />{r.title}
                                </Link>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      <div className="mt-3.5 flex flex-wrap gap-2">
                        {m.status === "PENDING" && (
                          <Button disabled={busy}
                            onClick={() => updateMilestone.mutate({ id: m.id, status: "IN_PROGRESS" })}>
                            <Play className="h-4 w-4" aria-hidden /> Start
                          </Button>)}
                        {m.status === "IN_PROGRESS" && (
                          <Button disabled={busy}
                            onClick={() => updateMilestone.mutate({ id: m.id, status: "COMPLETED" })}>
                            <CheckCircle2 className="h-4 w-4" aria-hidden /> Complete
                          </Button>)}
                        {(m.status === "COMPLETED" || m.status === "SKIPPED") && (
                          <Button variant="outline" disabled={busy}
                            onClick={() => updateMilestone.mutate({ id: m.id, status: "PENDING" })}>
                            <RotateCcw className="h-4 w-4" aria-hidden /> Reopen
                          </Button>)}
                        {(m.status === "PENDING" || m.status === "IN_PROGRESS") && (
                          <Button variant="ghost" disabled={busy}
                            onClick={() => updateMilestone.mutate({ id: m.id, status: "SKIPPED" })}>
                            Skip
                          </Button>)}
                        {busy && (
                          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#5b7290]" role="status">
                            <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />
                            Updating…</span>)}
                      </div>
                    </article>
                  </li>
                );
              })}
            </ol>
          )}
      </SectionCard>

      <SectionCard title="Regenerate path"
        subtitle="Choose a goal to rebuild the sequence from your latest profile.">
        {goalPicker("Regenerate Path")}
      </SectionCard>
      <QuickActions />
    </div>
  );
}

/* ------------------------------------------------------- dashboard section -- */

/** Phase 04 block for the student dashboard. Self-contained: an API error
 * shows an honest inline state and never breaks the rest of the dashboard. */
export function Phase04DashboardSection() {
  const q = useOverview();
  if (q.isLoading) {
    return (
      <SectionCard title="Personalized Recommendations"
        subtitle="Loading your matches…">
        <div className="grid animate-pulse gap-4 motion-reduce:animate-none sm:grid-cols-2 xl:grid-cols-4" aria-hidden>
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="rounded-2xl bg-[#eff6ff] p-5">
              <div className="h-10 w-10 rounded-full bg-[#dce8f7]" />
              <div className="mt-3 h-4 w-3/4 rounded bg-[#dce8f7]" />
              <div className="mt-2 h-3 w-1/2 rounded bg-[#e3eefb]" />
            </div>
          ))}
        </div>
      </SectionCard>
    );
  }
  if (q.isError || !q.data) {
    return (
      <SectionCard title="Personalized Recommendations"
        subtitle="Teachers, courses, mentors and resources matched to your profile.">
        <div className="space-y-4">
          <EmptyNote>Recommendations could not be loaded right now
            {(q.error as Error)?.message ? ` (${(q.error as Error).message})` : ""}.
            The rest of your dashboard is unaffected.</EmptyNote>
          <div className="flex flex-wrap gap-2.5">
            <Button variant="outline" onClick={() => void q.refetch()}>
              <RefreshCw className="h-4 w-4" aria-hidden /> Try Again
            </Button>
            <Link href="/student/recommendations" className={primaryLinkCls}>
              Explore Recommendations</Link>
          </div>
          <QuickActions />
        </div>
      </SectionCard>
    );
  }
  const d = q.data;
  const mixed: RecItem[] = [];
  for (let i = 0; mixed.length < 4; i++) {
    let added = false;
    for (const kind of PLURALS) {
      const item = d.recommendations[kind]?.[i];
      if (item && mixed.length < 4) { mixed.push(item); added = true; }
    }
    if (!added) break;
  }
  return (
    <div className="space-y-6">
      <SectionCard title="Personalized Recommendations"
        subtitle="Top matches across teachers, courses, mentors and resources."
        action={<Link href="/student/recommendations"
          className="inline-flex items-center gap-1 text-sm font-semibold text-[#0077e6] hover:underline">
          View All <ArrowRight className="h-4 w-4" aria-hidden /></Link>}>
        <div className="space-y-4">
          {d.profile.cold_start && <ColdStartBanner missing={d.profile.missing} />}
          {mixed.length
            ? (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {mixed.map((item) => (
                  <RecommendationCard key={`${item.kind}-${item.item_id}`} item={item} />
                ))}
              </div>
            )
            : <EmptyNote>No recommendations yet. Complete your onboarding and
                assessment, then check back.</EmptyNote>}
        </div>
      </SectionCard>
      <LearningPathStrip path={d.learning_path} />
      <QuickActions />
    </div>
  );
}
