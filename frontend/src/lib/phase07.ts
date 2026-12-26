/** Phase 07 AI Teaching Assistant typed client helpers.
 * Contract (backend sibling): all endpoints live under /api/v1/phase07
 * (api() adds the /api/v1 base). Every shape is rendered defensively:
 * optional fields may be missing while the backend rolls out. */
import { api, ApiError } from "./api";

export const p7 = <T,>(path: string, options: RequestInit = {}) =>
  api<T>(`/phase07${path}`, options);
export const p7post = <T,>(path: string, body?: unknown) =>
  p7<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
export const p7patch = <T,>(path: string, body: unknown) =>
  p7<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const p7put = <T,>(path: string, body: unknown) =>
  p7<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const p7del = <T,>(path: string) => p7<T>(path, { method: "DELETE" });

/** Turn API failures into clear, honest UI copy (policy / quota first). */
export function p7ErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429)
      return `Daily AI limit reached. ${error.message} Your quota resets tomorrow — your conversations and saved study material are still here.`;
    if (error.status === 403)
      return `This is not allowed by the AI policy for this course or assignment. ${error.message}`;
    if (error.status === 404)
      return `Not found. ${error.message}`;
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

/* ------------------------------------------------------------ status */

export interface ProviderInfo {
  configured?: boolean;
  mode?: string;
  label?: string;
  provider?: string | null;
  model?: string | null;
}
export interface Quota {
  daily_limit?: number | null;
  used_today?: number | null;
  remaining?: number | null;
}
export interface Phase07Status {
  llm?: ProviderInfo;
  embedding?: ProviderInfo;
  features?: Record<string, boolean> | string[];
  quota?: Quota;
}

/** Honest one-line provider badge, e.g. course-grounded / not configured. */
export function providerBadge(status?: Phase07Status | null): string {
  const llm = status?.llm;
  if (!llm) return "Checking AI provider…";
  if (llm.label) return llm.label;
  if (llm.configured)
    return llm.model ? `AI model connected · ${llm.model}` : "AI model connected";
  return "Course-grounded answers · no AI model configured";
}

export function featureEnabled(
  status: Phase07Status | null | undefined, key: string,
): boolean {
  const f = status?.features;
  if (!f) return true; // unknown: let the API decide, surface its error
  if (Array.isArray(f)) return f.includes(key);
  return f[key] !== false;
}

/* ------------------------------------------------------------ context */

export interface EnrolledCourse {
  id: string; title: string; progress_percent?: number | null;
}
export interface LearningStats {
  enrolled?: number | null;
  completed?: number | null;
  lessons_done?: number | null;
  lessons_total?: number | null;
  overall_progress_percent?: number | null;
  total_xp?: number | null;
}
export interface Phase07Context {
  enrolled_courses?: EnrolledCourse[];
  stats?: LearningStats;
  weak_areas?: string[];
  strengths?: string[];
  academic_level?: string | null;
  explanation_modes?: { value: string; label: string }[] | string[];
}

export const EXPLANATION_MODES: { value: string; label: string }[] = [
  { value: "beginner", label: "Beginner" },
  { value: "simple", label: "Simple Explanation" },
  { value: "detailed", label: "Detailed" },
  { value: "technical", label: "Technical" },
  { value: "step_by_step", label: "Step-by-Step" },
  { value: "example_based", label: "Example-Based" },
];

export function modesFromContext(
  ctx?: Phase07Context | null,
): { value: string; label: string }[] {
  const raw = ctx?.explanation_modes;
  if (!raw?.length) return EXPLANATION_MODES;
  const mapped = raw.map((m) =>
    typeof m === "string"
      ? { value: m, label: EXPLANATION_MODES.find((x) => x.value === m)?.label ?? prettyKey(m) }
      : { value: m.value, label: m.label || prettyKey(m.value) });
  return mapped.length ? mapped : EXPLANATION_MODES;
}

export const prettyKey = (s?: string | null) =>
  (s ?? "").replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());

/* ------------------------------------------------------- conversations */

export interface Citation {
  id?: string;
  title?: string;
  lesson?: string | null;
  page?: number | string | null;
  excerpt?: string | null;
  relevance?: number | null;
}
export interface ChatMsg {
  id: string;
  role: string;
  content: string;
  agent?: string | null;
  provider_mode?: string | null;
  mode_label?: string | null;
  citations?: Citation[];
  followups?: string[];
  created_at?: string;
  feedback?: boolean | number | { helpful?: boolean; rating?: number } | null;
}
export interface ConversationSummary {
  id: string;
  title?: string | null;
  updated_at?: string;
  message_count?: number | null;
  course_id?: string | null;
}
export interface ConversationDetail extends ConversationSummary {
  messages?: ChatMsg[];
}
export interface ChatResult {
  conversation_id?: string;
  message?: ChatMsg;
  quota?: Quota;
}

export function feedbackState(
  fb: ChatMsg["feedback"],
): boolean | null {
  if (fb == null) return null;
  if (typeof fb === "boolean") return fb;
  if (typeof fb === "number") return fb > 0 ? true : fb < 0 ? false : null;
  if (typeof fb.helpful === "boolean") return fb.helpful;
  if (typeof fb.rating === "number") return fb.rating > 0;
  return null;
}

/* ------------------------------------------------------------- study */

/** Canonical backend study types (summary/notes/outline/flashcards/
 * terminology/revision_plan); labels keep the reference-image wording. */
export const STUDY_TYPES: { value: string; label: string }[] = [
  { value: "notes", label: "Study Notes" },
  { value: "flashcards", label: "Flashcards" },
  { value: "summary", label: "Lesson Summary" },
  { value: "revision_plan", label: "Revision Plan" },
  { value: "outline", label: "Mind Map Outline" },
  { value: "terminology", label: "Key Terminology" },
];
export interface Flashcard { front: string; back: string }
export interface StudyItem {
  id: string;
  type?: string;
  title?: string;
  content_markdown?: string;
  flashcards?: Flashcard[];
  citations?: Citation[];
  generated_label?: string | null;
  created_at?: string;
}

/* ---------------------------------------------------------- practice */

export interface PracticeQuestion {
  id: string;
  type?: string;
  prompt: string;
  options?: string[];
}
export interface PracticeSet {
  id: string;
  title?: string;
  generated_label?: string | null;
  questions?: PracticeQuestion[];
}
export interface PracticeResultItem {
  question_id: string;
  correct?: boolean;
  explanation?: string | null;
  correct_answer?: string | null;
}
export interface PracticeSubmission {
  score_percent?: number | null;
  correct?: number | null;
  total?: number | null;
  xp_awarded?: number | { points?: number; awarded?: boolean } | null;
  results?: PracticeResultItem[];
  weak_areas?: string[];
}

export function xpAwardedValue(
  xp: PracticeSubmission["xp_awarded"],
): number | null {
  if (typeof xp === "number") return xp;
  if (xp && typeof xp === "object" && typeof xp.points === "number")
    return xp.points;
  return null;
}

/* ---------------------------------------------------------- insights */

export interface Insight {
  title: string;
  detail?: string;
  evidence?: string | null;
  category?: string | null;
}
export interface InsightsResult {
  insights?: Insight[];
  weak_areas?: string[];
  strengths?: string[];
  generated_label?: string | null;
}

/* ---------------------------------------------------- teacher / admin */

export interface KnowledgeDoc {
  id: string;
  title?: string | null;
  filename?: string | null;
  original_filename?: string | null;
  status?: string | null;
  index_status?: string | null;
  ai_accessible?: boolean;
  is_ai_accessible?: boolean;
  chunk_count?: number | null;
  error?: string | null;
  created_at?: string;
  updated_at?: string;
  [key: string]: unknown;
}
export interface CourseAiSettings {
  instructions?: string | null;
  ai_instructions?: string | null;
  enabled?: boolean;
  ai_enabled?: boolean;
  [key: string]: unknown;
}
export interface FaqItem {
  question?: string;
  topic?: string;
  count?: number;
  student_count?: number;
  [key: string]: unknown;
}
export interface FaqThreshold { min_students: number; min_asks: number }
export interface AiConfig {
  temperature?: number | null;
  max_tokens?: number | null;
  daily_quota?: number | null;
  daily_limit?: number | null;
  features?: Record<string, boolean>;
  llm?: ProviderInfo;
  embedding?: ProviderInfo;
  [key: string]: unknown;
}

/** Defensive list extraction: {items:[...]} or a bare array. */
export function itemsOf<T>(data: { items?: T[] } | T[] | null | undefined): T[] {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  return Array.isArray(data.items) ? data.items : [];
}

/** Flatten a loosely-typed aggregate object into label/value pairs. */
export function aggregatePairs(
  value: unknown, depth = 0,
): [string, string][] {
  if (value == null || depth > 2) return [];
  if (Array.isArray(value)) {
    return value.flatMap((row, i) => {
      if (row && typeof row === "object") {
        const entries = Object.entries(row as Record<string, unknown>)
          .filter(([, v]) => v != null && typeof v !== "object")
          .map(([k, v]) => `${prettyKey(k)}: ${String(v)}`);
        return entries.length ? [[`#${i + 1}`, entries.join(" · ")] as [string, string]] : [];
      }
      return [[`#${i + 1}`, String(row)] as [string, string]];
    });
  }
  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>).flatMap(([k, v]) => {
      if (v == null) return [];
      if (typeof v === "object")
        return aggregatePairs(v, depth + 1).map(
          ([sub, val]) => [`${prettyKey(k)} — ${sub}`, val] as [string, string]);
      return [[prettyKey(k), String(v)] as [string, string]];
    });
  }
  return [["Value", String(value)]];
}
