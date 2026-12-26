/** Phase 05 gamification: typed client for /api/v1/phase05/*.
 * Shapes mirror backend/app/modules/phase05/router.py exactly. */
import { api, API_URL, getToken } from "@/lib/api";

/* ---------------------------------------------------------------- types */

export interface LevelInfo {
  level: number; name: string; icon: string; benefits: string | null;
  total_xp: number; level_floor_xp: number;
  next_level: { level: number; name: string; min_xp: number } | null;
  next_level_xp: number | null; xp_to_next_level: number;
  progress_percent: number;
}

export interface StreakInfo {
  current_streak: number; longest_streak: number; total_active_days: number;
  run_start: string | null; active_today: boolean;
  freezes_banked: number; freezes_earned_total: number; max_freezes: number;
  timezone: string; today: string;
  calendar_90d: { date: string; active: boolean; freeze_used: boolean;
                  minutes: number; activity_count: number }[];
}

export interface DailyGoal {
  date: string; minutes: number; activity_count: number;
  target_minutes: number; met: boolean; rule: string;
}

export interface BadgeItem {
  id: string; code: string; name: string; description: string; icon: string;
  category: string; condition_type: string | null; threshold: number;
  is_active: boolean; earned: boolean; awarded_at: string | null;
  progress: number; progress_percent: number;
}

export interface ChallengeItem {
  id: string; challenge_id: string; code: string; title: string;
  description: string; period_type: "DAILY" | "WEEKLY" | "ONE_OFF" | string;
  metric: string; difficulty: string; progress: number; target: number;
  progress_percent: number; reward_xp: number; xp_awarded: number;
  status: string; period_key: string;
  window_start: string | null; window_end: string | null;
  completed_at: string | null;
}

export interface EquippedReward { code: string; name: string; icon: string }
export interface Equipped { frame: EquippedReward | null; title: EquippedReward | null }

export interface LeaderboardEntry {
  rank: number; display_name: string; xp: number; level: number;
  badges_count: number; avatar_key: string | null; equipped: Equipped;
  is_you: boolean; rank_change: number | null;
}

export interface LeaderboardYou {
  rank: number | null; public_rank: number | null; xp: number;
  opted_in: boolean; rank_change: number | null;
}

export interface LeaderboardData {
  window: string; subject: string | null; period_key: string;
  items: LeaderboardEntry[]; total: number; page: number; page_size: number;
  pages: number; you: LeaderboardYou; note: string;
}

export interface RewardItem {
  id: string; code: string; name: string; description: string;
  kind: "FRAME" | "TITLE" | "CERTIFICATE" | string; icon: string;
  unlock_type: string; unlock_value: string | null; is_active: boolean;
  unlocked: boolean; student_reward_id: string | null; is_equipped: boolean;
  awarded_at: string | null; verification_id: string | null;
}

export interface XpHistoryItem {
  id: string; action: string; points: number; detail: string | null;
  category: string | null; source_type: string | null;
  source_id: string | null; created_at: string;
}

export interface AnalyticsPoint {
  date: string; xp: number; activity_count: number; minutes: number;
}

export interface GamificationDashboard {
  level: LevelInfo; total_xp: number; week_xp: number;
  streak: StreakInfo; daily_goal: DailyGoal;
  badges_recent: BadgeItem[]; badges_earned: number; badges_total: number;
  badges_by_category: Record<string, { earned: number; total: number }>;
  active_challenges: ChallengeItem[];
  leaderboard_position: LeaderboardYou;
  equipped: Equipped;
  learning_path: { id: string; goal: string; milestones_total: number;
                   milestones_completed: number; percent: number } | null;
  analytics: { "7d": AnalyticsPoint[]; "30d": AnalyticsPoint[];
               all: AnalyticsPoint[] };
}

export interface GamificationSettings {
  timezone: string; leaderboard_opt_in: boolean;
  display_mode: "full" | "first_initial" | "alias" | string;
  alias: string | null; show_avatar: boolean;
  notification_prefs: Record<string, boolean>;
  xp_notify_mode: "threshold" | "immediate" | "off" | string;
}

export interface StudySession {
  id: string; subject: string | null; status: string;
  started_at: string; last_heartbeat_at: string; heartbeat_count: number;
  ended_at: string | null; duration_minutes: number | null;
  is_valid: boolean | null;
  daily_goal?: DailyGoal; streak?: StreakInfo;
}

export interface LevelRow {
  level: number; name: string; min_xp: number; benefits: string | null;
  icon: string; reached: boolean;
}

/* ------------------------------------------------------------ admin types */

export interface XpConfigItem {
  id: string; key: string; points: number; label: string;
  description: string | null; is_active: boolean;
}
export interface AdminLevel {
  id: string; level: number; name: string; min_xp: number;
  benefits: string | null; icon: string; is_active: boolean;
}
export interface AdminBadge {
  id: string; code: string; name: string; description: string; icon: string;
  category: string; condition_type: string | null;
  condition_threshold: number; is_active: boolean;
}
export interface AdminChallenge {
  id: string; code: string; title: string; description: string;
  period_type: string; metric: string; target_count: number;
  reward_xp: number; difficulty: string;
  starts_at: string | null; ends_at: string | null;
  is_active: boolean; is_template: boolean;
}
export interface AdminReward {
  id: string; code: string; name: string; description: string; kind: string;
  unlock_type: string; unlock_value: string | null; icon: string;
  is_active: boolean;
}
export interface AdminActivityItem extends XpHistoryItem { student_id: string }
export interface AdminAnalytics {
  total_xp_awarded: number; xp_7d: number; xp_30d: number;
  active_students_7d: number; active_students_30d: number;
  badges_awarded: number; rewards_awarded: number;
  by_action: Record<string, { events: number; xp: number }>;
  audit_events: number;
}

/* -------------------------------------------------------------- constants */

/** Challenge metrics accepted by the backend (catalog.METRICS). */
export const CHALLENGE_METRICS = [
  "learning_activities", "assessment_questions", "study_minutes",
  "milestones", "sessions", "xp_earned", "assessments", "weak_review",
  "weak_improvement",
] as const;

/** Badge condition types the backend can evaluate (badges.badge_metrics). */
export const BADGE_CONDITIONS = [
  "first_activity", "active_days", "streak_days", "course_complete",
  "lesson_complete", "path_completed", "categories_explored",
  "perfect_assessments", "assessments_completed", "quick_high_assessment",
  "high_assessments_90", "high_assessment_80", "weekly_challenges_completed",
  "goals_created", "research_started", "total_xp",
] as const;

export const NOTIFICATION_CATEGORIES = [
  "xp", "level", "badge", "challenge", "streak", "leaderboard",
] as const;

/** XP category tags used by Phase 03 assessments (subject leaderboard). */
export const SUBJECTS = [
  "Programming Fundamentals", "Object-Oriented Programming",
  "Data Structures", "Algorithms", "Database Management", "Web Development",
  "Computer Networks", "Operating Systems", "Artificial Intelligence",
  "Software Engineering",
] as const;

export const TIMEZONES = [
  "Asia/Karachi", "Asia/Dubai", "Asia/Kolkata", "Asia/Dhaka", "Asia/Kathmandu",
  "Asia/Colombo", "Asia/Singapore", "Asia/Kuala_Lumpur", "Asia/Jakarta",
  "Asia/Bangkok", "Asia/Shanghai", "Asia/Tokyo", "Asia/Riyadh",
  "Europe/London", "Europe/Berlin", "Europe/Paris", "Africa/Cairo",
  "Africa/Lagos", "America/New_York", "America/Chicago", "America/Denver",
  "America/Los_Angeles", "America/Toronto", "America/Sao_Paulo",
  "Australia/Sydney", "Pacific/Auckland", "UTC",
] as const;

export const prettyKey = (key: string) =>
  key.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const categoryLabel = (category: string) => prettyKey(category);

/* ------------------------------------------------------------ student API */

const BASE = "/phase05";

export const getGamificationDashboard = () =>
  api<GamificationDashboard>(`${BASE}/dashboard`);

export const getBadges = () =>
  api<{ items: BadgeItem[]; earned: number; total: number }>(`${BASE}/badges`);

export const getChallenges = () =>
  api<{ items: ChallengeItem[]; history: ChallengeItem[] }>(`${BASE}/challenges`);

export type LeaderboardWindow =
  "global" | "weekly" | "monthly" | "subject" | "peers";

export const getLeaderboard = (window: LeaderboardWindow,
                               opts: { subject?: string; page?: number;
                                       pageSize?: number } = {}) => {
  const params = new URLSearchParams({ window,
    page: String(opts.page ?? 1), page_size: String(opts.pageSize ?? 20) });
  if (opts.subject) params.set("subject", opts.subject);
  return api<LeaderboardData>(`${BASE}/leaderboard?${params}`);
};

export const getRewards = () =>
  api<{ items: RewardItem[]; equipped: Equipped }>(`${BASE}/rewards`);

export const equipReward = (rewardId: string) =>
  api<{ equipped: Equipped }>(`${BASE}/rewards/${rewardId}/equip`,
    { method: "POST" });

/** Certificate is Markdown text, not JSON: raw fetch with the bearer token,
 * then hand the browser an object URL to download as .md. */
export async function downloadCertificate(reward: RewardItem): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_URL}${BASE}/rewards/${reward.id}/certificate`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    credentials: "include",
  });
  if (!res.ok) {
    let message = `Certificate download failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
    } catch { /* keep default */ }
    throw new Error(message);
  }
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1]
    ?? `${reward.code}-certificate.md`;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename.endsWith(".md") ? filename : `${filename}.md`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export const getXpHistory = (page = 1, pageSize = 20) =>
  api<{ items: XpHistoryItem[]; total: number; page: number;
        page_size: number; total_xp: number; ledger_total_xp: number }>(
    `${BASE}/xp-history?page=${page}&page_size=${pageSize}`);

export const getLevels = () =>
  api<{ current: LevelInfo; levels: LevelRow[] }>(`${BASE}/levels`);

export const getGamificationSettings = () =>
  api<GamificationSettings>(`${BASE}/settings`);

export const putGamificationSettings = (body: Partial<GamificationSettings>) =>
  api<GamificationSettings>(`${BASE}/settings`,
    { method: "PUT", body: JSON.stringify(body) });

export const startStudySession = (subject?: string) =>
  api<StudySession>(`${BASE}/study-sessions/start`,
    { method: "POST", body: JSON.stringify({ subject: subject || null }) });

export const heartbeatStudySession = (sessionId: string) =>
  api<StudySession>(`${BASE}/study-sessions/${sessionId}/heartbeat`,
    { method: "POST" });

export const endStudySession = (sessionId: string) =>
  api<StudySession>(`${BASE}/study-sessions/${sessionId}/end`,
    { method: "POST" });

/* -------------------------------------------------------------- admin API */

export const adminGetAnalytics = () =>
  api<AdminAnalytics>(`${BASE}/admin/analytics`);
export const adminGetXpConfig = () =>
  api<{ items: XpConfigItem[] }>(`${BASE}/admin/xp-config`);
export const adminPutXpConfig = (key: string,
                                 body: Partial<Omit<XpConfigItem, "id" | "key">>) =>
  api<XpConfigItem>(`${BASE}/admin/xp-config/${encodeURIComponent(key)}`,
    { method: "PUT", body: JSON.stringify(body) });
export const adminGetLevels = () =>
  api<{ items: AdminLevel[] }>(`${BASE}/admin/levels`);
export const adminCreateLevel = (body: Partial<AdminLevel>) =>
  api<AdminLevel>(`${BASE}/admin/levels`,
    { method: "POST", body: JSON.stringify(body) });
export const adminPutLevel = (level: number, body: Partial<AdminLevel>) =>
  api<AdminLevel>(`${BASE}/admin/levels/${level}`,
    { method: "PUT", body: JSON.stringify(body) });
export const adminGetBadges = () =>
  api<{ items: AdminBadge[] }>(`${BASE}/admin/badges`);
export const adminCreateBadge = (body: Partial<AdminBadge>) =>
  api<AdminBadge>(`${BASE}/admin/badges`,
    { method: "POST", body: JSON.stringify(body) });
export const adminPutBadge = (id: string, body: Partial<AdminBadge>) =>
  api<AdminBadge>(`${BASE}/admin/badges/${id}`,
    { method: "PUT", body: JSON.stringify(body) });
export const adminGetChallenges = () =>
  api<{ items: AdminChallenge[] }>(`${BASE}/admin/challenges`);
export const adminCreateChallenge = (body: Record<string, unknown>) =>
  api<AdminChallenge>(`${BASE}/admin/challenges`,
    { method: "POST", body: JSON.stringify(body) });
export const adminPutChallenge = (id: string, body: Record<string, unknown>) =>
  api<AdminChallenge>(`${BASE}/admin/challenges/${id}`,
    { method: "PUT", body: JSON.stringify(body) });
export const adminGetRewards = () =>
  api<{ items: AdminReward[] }>(`${BASE}/admin/rewards`);
export const adminCreateReward = (body: Partial<AdminReward>) =>
  api<AdminReward>(`${BASE}/admin/rewards`,
    { method: "POST", body: JSON.stringify(body) });
export const adminPutReward = (id: string, body: Partial<AdminReward>) =>
  api<AdminReward>(`${BASE}/admin/rewards/${id}`,
    { method: "PUT", body: JSON.stringify(body) });
export const adminGetActivity = (page = 1, pageSize = 25, action?: string) => {
  const params = new URLSearchParams({ page: String(page),
    page_size: String(pageSize) });
  if (action) params.set("action", action);
  return api<{ items: AdminActivityItem[]; total: number; page: number;
               page_size: number }>(`${BASE}/admin/activity?${params}`);
};
