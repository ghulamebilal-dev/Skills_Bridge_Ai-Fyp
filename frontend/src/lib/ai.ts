/**
 * Phase 3 AI API contract types (prefix /ai under the existing /api/v1 base).
 * Fields are optional where the backend may omit them; UI must degrade
 * gracefully and never invent predictions or metrics.
 */

export type AiMode = "llm" | "deterministic_fallback" | string;

export interface AiModelStatus {
  name?: string;
  task?: string;
  status?: string;
  status_label?: string;
  version?: string | number | null;
  metrics?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export interface AiStatus {
  phase?: string | number;
  ai_configured?: boolean;
  provider?: {
    configured?: boolean;
    status_label?: string;
    provider?: string | null;
    model?: string | null;
  } | null;
  embedding?: {
    provider?: string | null;
    model?: string | null;
    dimension?: number | null;
    status_label?: string;
  } | null;
  models?: AiModelStatus[];
  detail?: string | null;
}

export interface Citation {
  document_id?: string;
  title?: string;
  chunk_id?: string;
  page?: number | null;
  snippet?: string;
  score?: number | null;
}

export interface SuggestedAction {
  label: string;
  href: string;
}

export interface ChatResponse {
  conversation_id?: string;
  message_id?: string;
  answer?: string;
  language?: string;
  intent?: string;
  mode?: AiMode;
  provider_status?: string;
  tools_used?: string[];
  citations?: Citation[];
  suggested_actions?: SuggestedAction[];
  execution_id?: string;
  disclaimer?: string;
}

export interface ConversationSummary {
  id: string;
  title?: string | null;
  message_count?: number;
  updated_at?: string;
}

export interface ChatMessage {
  id: string;
  role: string;
  content: string;
  language?: string;
  intent?: string | null;
  mode?: AiMode | null;
  citations?: Citation[] | null;
  tools_used?: string[] | null;
  suggested_actions?: SuggestedAction[] | null;
  disclaimer?: string | null;
  created_at?: string;
  feedback?: { rating?: number; comment?: string | null } | number | null;
}

export interface ConversationDetail {
  id: string;
  title?: string | null;
  messages?: ChatMessage[];
}

export interface AiDocument {
  id: string;
  title?: string | null;
  filename?: string;
  visibility?: string;
  status?: string;
  chunk_count?: number;
  is_sample?: boolean;
  owner_id?: string | null;
  created_at?: string;
  error?: string | null;
}

export interface TeacherRecommendation {
  teacher_id: string;
  name?: string;
  score?: number | null;
  breakdown?: Record<string, unknown> | unknown[] | null;
  reasons?: string[];
  subjects?: string[];
  levels?: string[];
  rating?: number | null;
  price_from_pkr?: number | null;
}

export interface CourseRecommendation {
  course_id: string;
  title?: string;
  score?: number | null;
  breakdown?: Record<string, unknown> | unknown[] | null;
  reasons?: string[];
  price_pkr?: number | null;
  level?: string | null;
  subject?: string | null;
}

export interface Recommendations<T> {
  method?: string;
  status_label?: string;
  items?: T[];
}

export interface AdaptiveQuestion {
  id: string;
  text?: string;
  prompt?: string;
  options?: string[];
  topic?: string | null;
  difficulty?: string | number | null;
}

export interface AdaptiveSession {
  id: string;
  status?: string;
  theta?: number | null;
  theta_se?: number | null;
  calibrated?: boolean;
  status_label?: string;
  question?: AdaptiveQuestion | null;
  answered?: number;
  total_planned?: number;
  last_correct?: boolean | null;
  summary?: {
    topic_performance?: unknown;
    gaps?: unknown;
    knowledge_gaps?: unknown;
    [key: string]: unknown;
  } | null;
  [key: string]: unknown;
}

export interface PerformancePrediction {
  status?: string;
  status_label?: string;
  prediction?: unknown;
  detail?: string | null;
  features_available?: unknown;
}

export interface TeacherDraft {
  draft?: string;
  mode?: AiMode;
  provider_status?: string;
  label?: string;
}

export interface TeacherInsights {
  students_count?: number;
  course_progress?: unknown;
  assessment_averages?: unknown;
  note?: string | null;
}

/** Generic admin row: render known fields, ignore the rest safely. */
export type AdminRow = Record<string, unknown> & { id?: string };

export interface AdminList {
  items?: AdminRow[];
  [key: string]: unknown;
}

/** Honest label for a chat/draft mode — fallback is never called an LLM. */
export function modeLabel(mode?: string | null): string {
  if (mode === "llm") return "LLM";
  if (mode === "deterministic_fallback") return "Deterministic fallback";
  return mode ? mode.replaceAll("_", " ") : "Deterministic fallback";
}

export type BadgeTone = "mint" | "amber" | "red" | "grey";

/** Tone for honest status labels from the contract. */
export function statusTone(label?: string | null): BadgeTone {
  const l = (label ?? "").toLowerCase();
  if (!l) return "grey";
  if (l.includes("not configured") || l.includes("not trained")
    || l.includes("required") || l.includes("pending")
    || l.includes("unavailable") || l.includes("fallback")) return "amber";
  if (l.includes("error") || l.includes("failed")) return "red";
  if (l.includes("available") || l.includes("configured")
    || l.includes("baseline") || l.includes("ready")
    || l.includes("trained") || l.includes("active")) return "mint";
  return "grey";
}

/** Format an unknown scalar for display; returns null for objects/arrays. */
export function fmtScalar(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "number") {
    return Number.isInteger(value) ? value.toLocaleString("en-PK")
      : value.toFixed(Math.abs(value) < 1 ? 3 : 2);
  }
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string") return value;
  return null;
}

/** Flatten a breakdown/features value into [label, value] display pairs. */
export function breakdownPairs(value: unknown): [string, string][] {
  if (!value) return [];
  if (Array.isArray(value)) {
    return value.flatMap((entry, i): [string, string][] => {
      if (entry && typeof entry === "object") {
        const rec = entry as Record<string, unknown>;
        const name = fmtScalar(rec.name ?? rec.label ?? rec.feature ?? rec.key);
        const val = fmtScalar(rec.value ?? rec.score ?? rec.contribution);
        if (name && val) return [[name, val]];
        return Object.entries(rec).flatMap(([k, v]) => {
          const s = fmtScalar(v);
          return s ? [[k.replaceAll("_", " "), s] as [string, string]] : [];
        });
      }
      const s = fmtScalar(entry);
      return s ? [[`Item ${i + 1}`, s]] : [];
    });
  }
  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>).flatMap(([k, v]) => {
      const s = fmtScalar(v);
      return s ? [[k.replaceAll("_", " "), s] as [string, string]] : [];
    });
  }
  const s = fmtScalar(value);
  return s ? [["Value", s]] : [];
}
