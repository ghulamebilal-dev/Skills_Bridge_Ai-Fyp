import { API_URL, getToken } from "./api";

export interface Course {
  id: string; teacher_id: string; teacher_name?: string | null; teacher_user_id?: string | null; title: string;
  description: string; subject?: string | null; level_code?: string | null;
  price_pkr: number; duration_minutes: number; status: string;
  enrolled_count: number; lessons_count: number; enrolled?: boolean;
  enrollment_status?: string | null;
  progress?: { total_lessons: number; completed_lessons: number; percent: number;
               next_lesson_id: string | null };
  modules?: CourseModule[];
}
export interface CourseModule {
  id: string; title: string;
  lessons: { id: string; title: string; content: string | null;
             video_url: string | null; duration_minutes: number;
             is_preview: boolean; accessible: boolean; completed: boolean;
             materials: { id: string; title: string; original_filename: string;
                          size_bytes: number }[] }[];
}
export interface Assessment {
  id: string; title: string; description?: string | null; subject_name: string;
  topic?: string | null; level_code?: string | null; duration_minutes: number;
  max_attempts: number; pass_percent: number; is_published: boolean; is_practice?: boolean;
  questions_count: number; course_service_id?: string | null;
  questions?: { id: string; prompt: string; options: string[]; difficulty: string;
                topic?: string | null; points: number }[];
}
export interface Attempt {
  id: string; assessment_id: string; assessment_title?: string | null;
  status: string; percent: number | null; passed: boolean | null;
  score_points: number | null; max_points: number | null;
  submitted_at: string | null; deadline?: string; assessment?: Assessment;
  results?: { question_id: string; is_correct: boolean; correct_option_index: number }[];
}

/** Authenticated file download (private materials/documents). */
export async function downloadFile(path: string, filename: string) {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${getToken() ?? ""}` }, credentials: "include",
  });
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
}

export const fmtDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("en-PK", { dateStyle: "medium", timeStyle: "short" }) : "—";
