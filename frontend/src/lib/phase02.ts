/** Phase 02 dashboard API contract (backend implements these exactly). */
import { API_URL, type User } from "./api";

export type Role = User["role"];

export interface ActivityItem { title: string; detail?: string | null; created_at: string }
export interface NotificationItem {
  id: string; kind?: string; title: string; body?: string;
  link?: string | null; is_read: boolean; created_at: string;
}
export interface SeriesPoint { label: string; value: number }

export interface Phase02Dashboard {
  role: Role;
  full_name: string;
  notifications: { items: NotificationItem[]; unread: number };
  recent_activity: ActivityItem[];
  // student
  profile_completion?: number;
  academic_level?: string | null;
  counts?: Record<string, number>;
  activity_series?: SeriesPoint[];
  // teacher / researcher / psychologist
  verification_status?: string | null;
  verification_note?: string | null;
  earnings?: { total_pkr: number; series: SeriesPoint[]; sandbox: boolean };
  rating?: { avg: number; count: number } | null;
  research_interests?: string[];
  upcoming_sessions?: { id: string; starts_at: string; client_name?: string | null; status: string }[];
  // admin
  verification_requests?: VerificationRequest[];
  system_health?: { database: string; api: string; uptime_seconds: number };
}

export interface VerificationRequest {
  id: string; kind: string; full_name?: string | null; email?: string | null;
  verification_status: string; detail?: string | null; created_at: string;
}

/** Loose profile record: common fields + role fields from the contract. */
export type Phase02Profile = {
  full_name: string; email: string; phone?: string | null; timezone: string;
  avatar_url?: string | null; role: Role;
  verification_status?: string | null; verification_note?: string | null;
  [key: string]: unknown;
};

export interface AvailabilitySlot { weekday: number; start: string; end: string }
export interface SearchItem { title: string; subtitle?: string | null; href: string; kind?: string }

export const PROFILE_PATH: Record<Role, string> = {
  STUDENT: "/student/profile", TEACHER: "/expert/profile",
  RESEARCHER: "/researcher/profile", PSYCHOLOGIST: "/psychologist/profile",
  ADMIN: "/admin/settings",
};
export const SETTINGS_PATH: Record<Role, string> = {
  STUDENT: "/student/settings", TEACHER: "/expert/settings",
  RESEARCHER: "/researcher/settings", PSYCHOLOGIST: "/psychologist/settings",
  ADMIN: "/admin/settings",
};

/** Resolve a possibly-relative avatar_url against the API origin. */
export function avatarSrc(url?: string | null): string | null {
  if (!url) return null;
  if (/^(https?:|blob:|data:)/.test(url)) return url;
  const origin = API_URL.replace(/\/api\/v1\/?$/, "");
  return `${origin}${url.startsWith("/") ? "" : "/"}${url}`;
}

export const fmtDateTime = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("en-PK", { dateStyle: "medium", timeStyle: "short" }) : "—";
export const fmtDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-PK", { dateStyle: "medium" }) : "—";

export function fmtUptime(seconds?: number): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  const s = Math.max(0, Math.floor(seconds));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600),
    m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
