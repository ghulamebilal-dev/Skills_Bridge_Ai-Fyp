/** Phase 06 LMS typed client helpers. Contract: docs/PHASE06_API.md.
 * All endpoints live under /api/v1/lms (api() adds the /api/v1 base). */
import { api, API_URL, getToken } from "./api";

export interface Category {
  id: string; name: string; slug: string; description?: string | null;
  is_active: boolean; sort_order: number;
}
export interface Progress {
  total_lessons: number; completed_lessons: number; percent: number;
  next_lesson_id?: string | null;
}
export interface Material {
  id: string; title: string; lesson_id?: string | null; course_id: string;
  material_kind: string; original_filename: string; content_type: string;
  size_bytes: number; is_demo: boolean; created_at: string;
  download_url: string;
}
export interface Lesson {
  id: string; module_id: string; title: string; lesson_type: string;
  order_index: number; duration_minutes: number; is_preview: boolean;
  accessible: boolean; completed: boolean;
  content?: string | null; video_url?: string | null;
  video_provider?: string | null; video_embed_url?: string | null;
  external_url?: string | null;
  video_position_seconds?: number; video_duration_seconds?: number | null;
  watch_percent?: number; materials: Material[];
}
export interface CourseModule {
  id: string; title: string; description?: string | null;
  order_index: number; lessons: Lesson[];
}
export interface Course {
  id: string; title: string; description: string; status: string;
  lms_status: string; price_pkr: number; is_free: boolean;
  category?: Category | null; category_id?: string | null;
  subject?: string | null; level_code?: string | null;
  difficulty?: string | null; objectives: string[];
  prerequisites_text?: string | null; prerequisite_mode: string;
  prerequisite_courses: { id: string; title: string }[];
  language: string; mode: string; total_duration_minutes?: number | null;
  thumbnail_url?: string | null; is_demo: boolean;
  teacher: { id: string; user_id: string; full_name: string;
    headline?: string | null; verification_status?: string };
  enrolled_count: number; modules_count: number; lessons_count: number;
  rating: { average: number; count: number } | null;
  published_at?: string | null; created_at: string; updated_at: string;
  moderation_note?: string | null; can_publish?: boolean;
  publish_block_reason?: string | null;
  enrolled?: boolean; enrollment_status?: string | null;
  progress?: Progress | null;
  missing_prerequisites?: { id: string; title: string }[];
  modules?: CourseModule[]; course_materials?: Material[];
  completion?: CompletionBreakdown | null;
  enrollment?: { id: string; status: string; enrolled_at: string;
    completed_at?: string | null; last_lesson_id?: string | null;
    last_accessed_at?: string | null };
}
export interface CompletionBreakdown {
  course_id: string;
  config: { required_lesson_percent: number; require_all_assignments: boolean;
    require_all_quizzes_passed: boolean; min_attendance_percent?: number | null };
  lessons: Progress & { required_percent: number; met: boolean };
  assignments: { published: number; evaluated: number; required: boolean; met: boolean };
  quizzes: { published: number; passed: number; required: boolean; met: boolean };
  attendance: { marked: number; counted: number; attended: number;
    percent: number | null; by_status: Record<string, number>;
    required_percent?: number | null; met: boolean };
  complete: boolean;
}
export interface XpAward {
  awarded: boolean; points: number; total_xp?: number;
  evaluation?: unknown;
}
export interface LiveClass {
  id: string; course_id: string; course_title?: string | null;
  module_id?: string | null; host_user_id: string; title: string;
  description?: string | null; starts_at: string; ends_at: string;
  duration_minutes: number; timezone: string; provider_type: string;
  state: string; is_demo: boolean; started_at?: string | null;
  ended_at?: string | null; cancelled_at?: string | null;
  participant_url?: string | null; recording_url?: string | null;
  join_window_opens_at: string;
  host_url?: string | null; provider_status?: string;
}
export interface Submission {
  id: string; assignment_id: string; student_id: string;
  student_name?: string | null; text_body?: string | null;
  original_filename?: string | null; content_type?: string | null;
  size_bytes?: number | null; has_file: boolean;
  download_url?: string | null; submitted_at: string; is_late: boolean;
  status: string; display_status: string; marks?: number | null;
  feedback?: string | null; evaluated_at?: string | null;
  xp_award?: XpAward | null; completion?: CompletionBreakdown | null;
}
export interface Assignment {
  id: string; course_id: string; course_title?: string | null;
  module_id?: string | null; title: string; instructions: string;
  deadline: string; max_marks: number; allowed_formats: string[];
  submission_type: string; allow_update_before_deadline: boolean;
  status: string; reference_material_id?: string | null; is_demo: boolean;
  created_at: string; my_submission?: Submission | null; my_status?: string;
}
export interface QuizQuestion {
  id: string; prompt: string; question_type: string; options: string[];
  points: number; order_index?: number;
  correct_option_index?: number | null; correct_answer_text?: string | null;
  explanation?: string | null;
}
export interface Quiz {
  id: string; course_id: string; course_title?: string | null;
  title: string; description?: string | null; duration_minutes: number;
  max_attempts: number; pass_percent: number;
  available_from?: string | null; available_until?: string | null;
  results_visibility: string; is_published: boolean; is_demo: boolean;
  questions_count: number; total_points: number; created_at: string;
  attempts_used?: number; attempts_remaining?: number;
  best_percent?: number | null; passed?: boolean;
  questions?: QuizQuestion[];
}
export interface QuizAttempt {
  id: string; quiz_id: string; quiz_title?: string | null;
  course_id?: string | null; student_id: string; status: string;
  grading_status: string; started_at: string;
  submitted_at?: string | null; deadline?: string | null;
  results_visible: boolean; score_points?: number | null;
  max_points?: number | null; percent?: number | null;
  passed?: boolean | null;
  questions?: QuizQuestion[];
  answers: { question_id: string; selected_option_index?: number | null;
    text_answer?: string | null; is_correct?: boolean | null;
    awarded_points?: number | null; grader_feedback?: string | null;
    correct_option_index?: number | null; explanation?: string | null }[];
  xp_award?: XpAward | null;
}
export interface Certificate {
  id: string; student_id: string; course_id: string;
  verification_id: string; name_on_certificate: string;
  course_title: string; issued_at: string; status: string;
  revoked_at?: string | null; revoke_reason?: string | null;
  download_url: string; verify_url: string;
}
export interface Announcement {
  id: string; course_id: string; title: string; body: string;
  created_by: string; is_hidden: boolean; created_at: string;
  notified_students?: number;
}
export interface Thread {
  id: string; course_id: string; lesson_id?: string | null;
  author_id: string; author_name?: string | null; title: string;
  body: string; is_hidden: boolean; replies_count: number;
  created_at: string; replies?: Reply[];
}
export interface Reply {
  id: string; thread_id: string; author_id: string;
  author_name?: string | null; body: string; is_hidden: boolean;
  created_at: string;
}
export interface StudentDashboard {
  enrolled_courses: number; in_progress_courses: number;
  completed_courses: number; pending_payment_courses: number;
  overall_progress_percent: number;
  learning_time: { study_session_minutes: number;
    completed_lesson_minutes: number; total_minutes: number;
    total_hours: number; method: string };
  total_xp: number; upcoming_live_classes: LiveClass[];
  pending_assignments: Assignment[]; recent_quiz_results: QuizAttempt[];
  attendance: { percent: number | null; marked: number; attended: number };
  certificates: number;
  continue_learning: { course: Course; progress: Progress;
    last_lesson_id?: string | null; last_accessed_at?: string | null }[];
}
export interface TeacherDashboard {
  published_courses: number; total_courses: number;
  courses_by_status: Record<string, number>; enrolled_students: number;
  upcoming_live_classes: LiveClass[];
  pending_assignment_evaluations: number; pending_quiz_grading: number;
  per_course: CourseAnalytics[];
}
export interface CourseAnalytics {
  course_id: string; title: string; lms_status: string;
  enrollments: number; pending_payment: number; completed: number;
  completion_rate_percent: number | null;
  average_quiz_percent: number | null; attendance_percent: number | null;
}
export interface AdminDashboard {
  moderation_enabled: boolean; course_review_queue: Course[];
  courses_by_status: Record<string, number>; categories: number;
  enrollments: { total: number; active: number; completed: number;
    pending_payment: number };
  reported_content: { open: number; total: number };
  assignments: { total: number; published: number; submissions: number;
    pending_evaluation: number };
  live_classes: { total: number; upcoming: number; cancelled: number };
  certificates: { total: number; valid: number; revoked: number };
  learning_analytics: { lessons_completed: number;
    course_quiz_attempts: number; course_completions: number };
}
export interface ProviderStatus {
  external_link?: { status: string; detail?: string };
  env_api?: { status: string; detail?: string };
  legacy_webrtc?: { status: string; detail?: string };
  [key: string]: unknown;
}

export const lms = <T,>(path: string, options: RequestInit = {}) =>
  api<T>(`/lms${path}`, options);
export const post = <T,>(path: string, body?: unknown) =>
  lms<T>(path, { method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body) });
export const patch = <T,>(path: string, body: unknown) =>
  lms<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const put = <T,>(path: string, body: unknown) =>
  lms<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const del = <T,>(path: string) => lms<T>(path, { method: "DELETE" });

export const pretty = (s?: string | null) =>
  (s ?? "").replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
export const fmtDuration = (minutes?: number | null) => {
  if (!minutes) return "—";
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60); const m = minutes % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
};
export const toLocalInput = (iso?: string | null) => {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` +
    `T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
export const fromLocalInput = (v: string) => new Date(v).toISOString();

/** Authenticated file download (materials, submissions, certificates). */
export async function downloadFile(path: string, filename: string) {
  const url = path.startsWith("http") ? path
    : `${API_URL}${path.replace(/^\/api\/v1/, "")}`;
  const res = await fetch(url, {
    headers: getToken() ? { Authorization: `Bearer ${getToken()}` } : {},
  });
  if (!res.ok) {
    let msg = `Download failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = data.detail;
    } catch { /* keep default */ }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href; a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 5000);
}

/** Fetch an authenticated file as an object URL (PDF preview). */
export async function fetchObjectUrl(path: string): Promise<string> {
  const url = `${API_URL}${path.replace(/^\/api\/v1/, "")}`;
  const res = await fetch(url, {
    headers: getToken() ? { Authorization: `Bearer ${getToken()}` } : {},
  });
  if (!res.ok) throw new Error(`Could not load file (${res.status})`);
  return URL.createObjectURL(await res.blob());
}

export const xpMessage = (award?: XpAward | null) =>
  award?.awarded ? `+${award.points} XP earned` : null;
