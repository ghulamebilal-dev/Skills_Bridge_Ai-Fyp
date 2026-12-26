"use client";
/** Phase 06 teacher LMS screens: course management, builder, live classes,
 * assignments/quizzes grading, announcements, analytics. All /lms APIs. */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown, ArrowUp, BarChart3, BookOpen, CalendarClock, CheckCircle2,
  ClipboardCheck, Download, Eye, FileText, GraduationCap, Megaphone,
  Pencil, PlusCircle, Save, Send, Trash2, Upload, Users, Video,
} from "lucide-react";
import { pkr } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/phase02";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, ProgressBar, SectionCard,
  StatCard,
} from "@/components/role-shell";
import {
  Badge, Button, Field, Input, Select, Spinner, Textarea,
} from "@/components/ui";
import {
  AnnouncementsList, CourseCard, DemoBadge, LiveClassCard, MaterialRow,
  Notice, ProviderBanner, QueryState, Rating, StatusPill,
} from "@/components/phase06";
import {
  del, downloadFile, fmtDuration, fromLocalInput, lms, patch, post, pretty,
  put, toLocalInput, type Announcement, type Assignment, type Category,
  type Course, type CourseAnalytics, type LiveClass, type Quiz,
  type Submission, type TeacherDashboard,
} from "@/lib/phase06";

const manageHref = (id: string) => `/expert/lms/courses/${id}`;

function useMyCourses() {
  return useQuery({
    queryKey: ["lms-teacher-courses"],
    queryFn: () => lms<{ items: Course[] }>("/courses/mine"), retry: 1,
  });
}
function invalidateCourses(qc: ReturnType<typeof useQueryClient>, id?: string) {
  void qc.invalidateQueries({ queryKey: ["lms-teacher-courses"] });
  void qc.invalidateQueries({ queryKey: ["lms-teacher-dashboard"] });
  if (id) {
    void qc.invalidateQueries({ queryKey: ["lms-teacher-course", id] });
    void qc.invalidateQueries({ queryKey: ["lms-course-preview", id] });
  }
}

/* -------------------------------------------------------- course list */

export function TeacherCourseManagement() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState("all");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const dash = useQuery({
    queryKey: ["lms-teacher-dashboard"],
    queryFn: () => lms<TeacherDashboard>("/dashboard/teacher"), retry: 1,
  });
  const q = useMyCourses();
  const action = useMutation({
    mutationFn: ({ id, verb }: { id: string; verb: string }) =>
      verb === "delete" ? del(`/courses/${id}`)
        : post<Course>(`/courses/${id}/${verb}`),
    onSuccess: (_d, v) => {
      setErr(null);
      setMsg(v.verb === "publish" ? "Course published."
        : v.verb === "unpublish" ? "Course unpublished (back to draft)."
        : "Course deleted.");
      invalidateCourses(qc, v.id);
    },
    onError: (e: Error) => { setMsg(null); setErr(e.message); },
  });
  const states = ["all", "draft", "pending_approval", "published",
    "rejected", "suspended", "archived"];
  return (
    <div className="space-y-6">
      {dash.data && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Published courses" icon={BookOpen}
            value={String(dash.data.published_courses)}
            sub={`${dash.data.total_courses} total`} />
          <StatCard label="Enrolled students" icon={Users}
            value={String(dash.data.enrolled_students)}
            sub="Unique across your courses" />
          <StatCard label="Assignments to evaluate" icon={FileText}
            href="/expert/lms/assignments"
            value={String(dash.data.pending_assignment_evaluations)}
            sub="Submitted / under review" tone="amber" />
          <StatCard label="Quiz grading queue" icon={ClipboardCheck}
            href="/expert/lms/quizzes"
            value={String(dash.data.pending_quiz_grading)}
            sub="Short answers awaiting marks" tone="amber" />
        </div>
      )}
      <SectionCard title="Course Management"
        subtitle="Create, build and publish LMS courses"
        action={<Link href="/expert/lms/courses/new" className={primaryLinkCls}>
          <PlusCircle className="h-4 w-4" aria-hidden /> Create course</Link>}>
        {msg && <div className="mb-4"><Notice tone="success">{msg}</Notice></div>}
        {err && <div className="mb-4"><Notice tone="error">{err}</Notice></div>}
        <div className="mb-4 flex flex-wrap gap-1" role="tablist"
          aria-label="Course status filter">
          {states.map((s) => (
            <button key={s} type="button" role="tab"
              aria-selected={filter === s} onClick={() => setFilter(s)}
              className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition ${
                filter === s
                  ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                  : "bg-[#F5F9FF] text-[#47617f] hover:bg-[#EFF6FF]"}`}>
              {pretty(s)}
              {dash.data && s !== "all"
                && ` (${dash.data.courses_by_status[s] ?? 0})`}
            </button>
          ))}
        </div>
        <QueryState q={q}>
          {(d) => {
            const shown = d.items.filter(
              (c) => filter === "all" || c.lms_status === filter);
            return shown.length === 0 ? (
              <EmptyNote>
                No courses in this state. Create your first course to begin.
              </EmptyNote>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {shown.map((c) => (
                  <div key={c.id} className="min-w-0 space-y-2">
                    <CourseCard course={c} href={manageHref(c.id)}
                      footer={(
                        <span className="flex flex-col items-end gap-1">
                          <StatusPill status={c.lms_status} />
                          <Rating rating={c.rating} />
                        </span>
                      )} />
                    <div className="flex flex-wrap gap-2">
                      <Link href={manageHref(c.id)} className={outlineLinkCls}>
                        <Pencil className="h-4 w-4" aria-hidden /> Manage
                      </Link>
                      {c.lms_status !== "published" ? (
                        <Button disabled={action.isPending}
                          onClick={() => action.mutate(
                            { id: c.id, verb: "publish" })}>
                          Publish</Button>
                      ) : (
                        <Button variant="outline" disabled={action.isPending}
                          onClick={() => action.mutate(
                            { id: c.id, verb: "unpublish" })}>
                          Unpublish</Button>
                      )}
                      <Button variant="ghost" disabled={action.isPending}
                        aria-label={`Delete ${c.title}`}
                        onClick={() => {
                          if (window.confirm(
                            `Delete "${c.title}"? This cannot be undone.`)) {
                            action.mutate({ id: c.id, verb: "delete" });
                          }
                        }}>
                        <Trash2 className="h-4 w-4" aria-hidden /> Delete
                      </Button>
                    </div>
                    {c.moderation_note && (
                      <Notice tone="warn">Moderation: {c.moderation_note}</Notice>)}
                    {c.publish_block_reason && c.lms_status === "draft" && (
                      <Notice tone="warn">{c.publish_block_reason}</Notice>)}
                  </div>
                ))}
              </div>
            );
          }}
        </QueryState>
      </SectionCard>
    </div>
  );
}

/* ---------------------------------------------------------- course form */

interface CourseFormState {
  title: string; description: string; category_id: string;
  subject_name: string; level_code: string; difficulty: string;
  objectives: string; prerequisites_text: string;
  prerequisite_mode: string; prerequisite_course_ids: string[];
  language: string; price_pkr: string; total_duration_minutes: string;
}
const emptyForm: CourseFormState = {
  title: "", description: "", category_id: "", subject_name: "",
  level_code: "", difficulty: "beginner", objectives: "",
  prerequisites_text: "", prerequisite_mode: "warn",
  prerequisite_course_ids: [], language: "English", price_pkr: "0",
  total_duration_minutes: "",
};

export function CourseForm({ course }: { course?: Course }) {
  const router = useRouter();
  const qc = useQueryClient();
  const [form, setForm] = useState<CourseFormState>(() => course ? {
    title: course.title, description: course.description,
    category_id: course.category_id ?? "",
    subject_name: course.subject ?? "",
    level_code: course.level_code ?? "",
    difficulty: course.difficulty ?? "beginner",
    objectives: (course.objectives ?? []).join("\n"),
    prerequisites_text: course.prerequisites_text ?? "",
    prerequisite_mode: course.prerequisite_mode ?? "warn",
    prerequisite_course_ids:
      (course.prerequisite_courses ?? []).map((x) => x.id),
    language: course.language ?? "English",
    price_pkr: String(course.price_pkr ?? 0),
    total_duration_minutes: course.total_duration_minutes
      ? String(course.total_duration_minutes) : "",
  } : emptyForm);
  const [thumb, setThumb] = useState<File | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const cats = useQuery({
    queryKey: ["lms-categories"],
    queryFn: () => lms<{ items: Category[] }>("/categories"), retry: 1,
  });
  const others = useQuery({
    queryKey: ["lms-explore-all"],
    queryFn: () => lms<{ items: Course[] }>("/explore?limit=100"), retry: 1,
  });
  const set = (k: keyof CourseFormState, v: string | string[]) =>
    setForm((f) => ({ ...f, [k]: v }));

  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        title: form.title, description: form.description,
        category_id: form.category_id || null,
        subject_name: form.subject_name || null,
        level_code: form.level_code || null,
        difficulty: form.difficulty || null,
        objectives: form.objectives.split("\n").map((s) => s.trim())
          .filter(Boolean),
        prerequisites_text: form.prerequisites_text || null,
        prerequisite_mode: form.prerequisite_mode,
        prerequisite_course_ids: form.prerequisite_course_ids,
        language: form.language,
        price_pkr: Number(form.price_pkr) || 0,
        total_duration_minutes: form.total_duration_minutes
          ? Number(form.total_duration_minutes) : null,
      };
      let saved: Course;
      if (course) {
        const { prerequisite_course_ids, ...rest } = payload;
        saved = await patch<Course>(`/courses/${course.id}`, rest);
        await put(`/courses/${course.id}/prerequisites`, {
          prerequisite_course_ids,
          prerequisite_mode: form.prerequisite_mode,
        });
      } else {
        saved = await post<Course>("/courses", payload);
      }
      if (thumb) {
        const fd = new FormData();
        fd.append("file", thumb);
        await lms(`/courses/${saved.id}/thumbnail`,
          { method: "POST", body: fd });
      }
      return saved;
    },
    onSuccess: (saved) => {
      setErr(null);
      invalidateCourses(qc, saved.id);
      if (!course) {
        router.push(manageHref(saved.id));
      } else {
        setMsg("Course details saved.");
      }
    },
    onError: (e: Error) => setErr(e.message),
  });

  return (
    <div className="space-y-4">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      {course?.publish_block_reason && (
        <Notice tone="warn">{course.publish_block_reason}</Notice>)}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Course title">
          <Input value={form.title} aria-label="Course title"
            onChange={(e) => set("title", e.target.value)}
            placeholder="e.g. Python for Beginners" />
        </Field>
        <Field label="Category">
          <Select value={form.category_id} aria-label="Category"
            onChange={(e) => set("category_id", e.target.value)}>
            <option value="">No category</option>
            {(cats.data?.items ?? []).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>))}
          </Select>
        </Field>
      </div>
      <Field label="Description">
        <Textarea value={form.description} rows={4} aria-label="Description"
          onChange={(e) => set("description", e.target.value)}
          placeholder="What will students learn in this course?" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Subject">
          <Input value={form.subject_name} aria-label="Subject"
            onChange={(e) => set("subject_name", e.target.value)}
            placeholder="Programming" />
        </Field>
        <Field label="Level code">
          <Select value={form.level_code} aria-label="Level code"
            onChange={(e) => set("level_code", e.target.value)}>
            <option value="">Any</option>
            <option value="MATRIC">Matric</option>
            <option value="INTERMEDIATE">Intermediate</option>
            <option value="BS">BS</option>
            <option value="MPHIL_MS">MPhil/MS</option>
            <option value="PHD">PhD</option>
          </Select>
        </Field>
        <Field label="Difficulty">
          <Select value={form.difficulty} aria-label="Difficulty"
            onChange={(e) => set("difficulty", e.target.value)}>
            <option value="beginner">Beginner</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
            <option value="all_levels">All levels</option>
          </Select>
        </Field>
        <Field label="Language">
          <Input value={form.language} aria-label="Language"
            onChange={(e) => set("language", e.target.value)} />
        </Field>
        <Field label="Price (PKR, 0 = free)">
          <Input type="number" min={0} value={form.price_pkr}
            aria-label="Price in PKR"
            onChange={(e) => set("price_pkr", e.target.value)} />
        </Field>
        <Field label="Total duration (minutes)">
          <Input type="number" min={1} value={form.total_duration_minutes}
            aria-label="Total duration minutes"
            onChange={(e) => set("total_duration_minutes", e.target.value)} />
        </Field>
        <Field label="Thumbnail image">
          <Input type="file" accept="image/*" aria-label="Thumbnail image"
            onChange={(e) => setThumb(e.target.files?.[0] ?? null)} />
        </Field>
        <Field label="Prerequisite mode">
          <Select value={form.prerequisite_mode} aria-label="Prerequisite mode"
            onChange={(e) => set("prerequisite_mode", e.target.value)}>
            <option value="warn">Warn (allow enrolment)</option>
            <option value="block">Block enrolment</option>
          </Select>
        </Field>
      </div>
      <Field label="Learning objectives (one per line)">
        <Textarea value={form.objectives} rows={4} aria-label="Objectives"
          onChange={(e) => set("objectives", e.target.value)}
          placeholder={"Write small programs\nUse loops and functions"} />
      </Field>
      <Field label="Prerequisites (text)">
        <Textarea value={form.prerequisites_text} rows={2}
          aria-label="Prerequisites text"
          onChange={(e) => set("prerequisites_text", e.target.value)}
          placeholder="No prior experience needed." />
      </Field>
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-[#0F2A44]">
          Prerequisite courses</legend>
        <div className="flex max-h-40 flex-wrap gap-2 overflow-y-auto rounded-xl border border-[#DCE8F7] bg-[#F5F9FF] p-3">
          {(others.data?.items ?? [])
            .filter((c) => c.id !== course?.id).length === 0
            && <span className="text-sm text-[#5B7290]">
              No other published courses to choose from.</span>}
          {(others.data?.items ?? []).filter((c) => c.id !== course?.id)
            .map((c) => {
              const checked = form.prerequisite_course_ids.includes(c.id);
              return (
                <label key={c.id}
                  className={`flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${
                    checked ? "border-[#00c2ff] bg-[#EFF6FF] font-semibold"
                      : "border-[#DCE8F7] bg-white"}`}>
                  <input type="checkbox" checked={checked}
                    onChange={() => set("prerequisite_course_ids", checked
                      ? form.prerequisite_course_ids.filter((x) => x !== c.id)
                      : [...form.prerequisite_course_ids, c.id])} />
                  {c.title}
                </label>
              );
            })}
        </div>
      </fieldset>
      <Button disabled={form.title.trim().length < 4
        || form.description.trim().length < 10 || save.isPending}
        onClick={() => save.mutate()}>
        <Save className="h-4 w-4" aria-hidden />
        {save.isPending ? "Saving…"
          : course ? "Save course details" : "Create draft course"}
      </Button>
      {!course && (
        <p className="text-sm text-[#47617f]">
          The course starts as a draft. Add modules and lessons next, then
          publish. Only verified teachers can publish.
        </p>
      )}
    </div>
  );
}

export function CreateCourse() {
  return (
    <SectionCard title="Create Course"
      subtitle="Course details first — curriculum, assignments and quizzes come next">
      <CourseForm />
    </SectionCard>
  );
}

/* --------------------------------------------------- completion config */

function CompletionConfigForm({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    required_lesson_percent: "100", require_all_assignments: false,
    require_all_quizzes_passed: false, min_attendance_percent: "",
  });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-completion-config", courseId],
    queryFn: () => lms<{
      required_lesson_percent: number; require_all_assignments: boolean;
      require_all_quizzes_passed: boolean;
      min_attendance_percent?: number | null;
    }>(`/courses/${courseId}/completion-config`),
    retry: 1,
  });
  const [loadedConfig, setLoadedConfig] = useState<unknown>(null);
  if (q.data && loadedConfig !== q.data) {
    setLoadedConfig(q.data);
    setForm({
        required_lesson_percent: String(q.data.required_lesson_percent),
        require_all_assignments: q.data.require_all_assignments,
        require_all_quizzes_passed: q.data.require_all_quizzes_passed,
        min_attendance_percent: q.data.min_attendance_percent != null
          ? String(q.data.min_attendance_percent) : "",
    });
  }
  const save = useMutation({
    mutationFn: () => put(`/courses/${courseId}/completion-config`, {
      required_lesson_percent: Number(form.required_lesson_percent) || 100,
      require_all_assignments: form.require_all_assignments,
      require_all_quizzes_passed: form.require_all_quizzes_passed,
      min_attendance_percent: form.min_attendance_percent
        ? Number(form.min_attendance_percent) : null,
    }),
    onSuccess: () => {
      setErr(null); setMsg("Completion requirements saved.");
      void qc.invalidateQueries(
        { queryKey: ["lms-completion-config", courseId] });
    },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <div className="space-y-3">
      <h3 className="font-bold text-[#0a2540]">Completion &amp; certificate rules</h3>
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Required lesson completion (%)">
          <Input type="number" min={1} max={100}
            value={form.required_lesson_percent}
            aria-label="Required lesson percent"
            onChange={(e) => setForm({ ...form,
              required_lesson_percent: e.target.value })} />
        </Field>
        <Field label="Minimum attendance % (blank = not required)">
          <Input type="number" min={0} max={100}
            value={form.min_attendance_percent}
            aria-label="Minimum attendance percent"
            onChange={(e) => setForm({ ...form,
              min_attendance_percent: e.target.value })} />
        </Field>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.require_all_assignments}
          onChange={(e) => setForm({ ...form,
            require_all_assignments: e.target.checked })} />
        Require all assignments evaluated
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.require_all_quizzes_passed}
          onChange={(e) => setForm({ ...form,
            require_all_quizzes_passed: e.target.checked })} />
        Require all quizzes passed
      </label>
      <Button variant="outline" disabled={save.isPending}
        onClick={() => save.mutate()}>
        <Save className="h-4 w-4" aria-hidden /> Save completion rules
      </Button>
    </div>
  );
}

/* ---------------------------------------------------- curriculum builder */

export function CurriculumBuilder({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [moduleTitle, setModuleTitle] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [lessonForms, setLessonForms] = useState<Record<string, {
    title: string; lesson_type: string; content: string; video_url: string;
    external_url: string; duration_minutes: string; is_preview: boolean;
  }>>({});
  const [materialTitle, setMaterialTitle] = useState("");
  const [materialFile, setMaterialFile] = useState<File | null>(null);
  const [materialLesson, setMaterialLesson] = useState("");

  const q = useQuery({
    queryKey: ["lms-teacher-course", courseId],
    queryFn: () => lms<Course>(`/courses/${courseId}`), retry: 1,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["lms-teacher-course", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-course-preview", courseId] });
    invalidateCourses(qc);
  };
  const run = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { setErr(null); refresh(); },
    onError: (e: Error) => setErr(e.message),
  });
  const lessonForm = (moduleId: string) => lessonForms[moduleId] ?? {
    title: "", lesson_type: "text", content: "", video_url: "",
    external_url: "", duration_minutes: "15", is_preview: false,
  };
  const setLesson = (moduleId: string, patchObj: object) =>
    setLessonForms((f) => ({ ...f,
      [moduleId]: { ...lessonForm(moduleId), ...patchObj } }));

  return (
    <div className="space-y-5">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <div className="flex flex-wrap gap-2">
        <Input value={moduleTitle} aria-label="New module title"
          onChange={(e) => setModuleTitle(e.target.value)}
          placeholder="New module title" className="min-w-56 flex-1" />
        <Button disabled={moduleTitle.trim().length < 2 || run.isPending}
          onClick={() => run.mutate(async () => {
            await post(`/courses/${courseId}/modules`,
              { title: moduleTitle });
            setModuleTitle(""); setMsg("Module added.");
          })}>
          <PlusCircle className="h-4 w-4" aria-hidden /> Add module
        </Button>
      </div>

      <QueryState q={q}>
        {(c) => (c.modules ?? []).length === 0
          ? <EmptyNote>No modules yet. Add your first module above.</EmptyNote>
          : (
            <div className="space-y-5">
              {(c.modules ?? []).map((m, mi) => {
                const lf = lessonForm(m.id);
                return (
                  <section key={m.id}
                    className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="min-w-0 flex-1 font-bold text-[#0a2540]">
                        Module {mi + 1}: {m.title}</h3>
                      <Button variant="ghost" aria-label="Move module up"
                        disabled={mi === 0 || run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/courses/${courseId}/modules/${m.id}/move`,
                          { direction: "up" }))}>
                        <ArrowUp className="h-4 w-4" aria-hidden /></Button>
                      <Button variant="ghost" aria-label="Move module down"
                        disabled={mi === (c.modules ?? []).length - 1
                          || run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/courses/${courseId}/modules/${m.id}/move`,
                          { direction: "down" }))}>
                        <ArrowDown className="h-4 w-4" aria-hidden /></Button>
                      <Button variant="ghost" aria-label="Rename module"
                        onClick={() => {
                          const title = window.prompt("Module title", m.title);
                          if (title) {
                            run.mutate(() => patch(
                              `/courses/${courseId}/modules/${m.id}`,
                              { title }));
                          }
                        }}>
                        <Pencil className="h-4 w-4" aria-hidden /></Button>
                      <Button variant="ghost" aria-label="Delete module"
                        onClick={() => {
                          if (window.confirm(`Delete module "${m.title}" and its lessons?`)) {
                            run.mutate(() => del(
                              `/courses/${courseId}/modules/${m.id}`));
                          }
                        }}>
                        <Trash2 className="h-4 w-4" aria-hidden /></Button>
                    </div>
                    <ul className="mt-3 space-y-1.5">
                      {m.lessons.map((l, li) => (
                        <li key={l.id}
                          className="flex flex-wrap items-center gap-2 rounded-xl bg-white px-3 py-2 text-sm">
                          <BookOpen className="h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                          <span className="min-w-0 flex-1 truncate font-medium">
                            {l.title}</span>
                          <Badge tone="grey">{pretty(l.lesson_type)}</Badge>
                          {l.is_preview && <Badge>Preview</Badge>}
                          <span className="text-xs text-[#5B7290]">
                            {l.duration_minutes} min</span>
                          <button type="button" aria-label="Move lesson up"
                            disabled={li === 0}
                            className="text-[#47617f] hover:text-[#0077e6] disabled:opacity-40"
                            onClick={() => run.mutate(() => post(
                              `/courses/${courseId}/lessons/${l.id}/move`,
                              { direction: "up" }))}>
                            <ArrowUp className="h-4 w-4" aria-hidden /></button>
                          <button type="button" aria-label="Move lesson down"
                            disabled={li === m.lessons.length - 1}
                            className="text-[#47617f] hover:text-[#0077e6] disabled:opacity-40"
                            onClick={() => run.mutate(() => post(
                              `/courses/${courseId}/lessons/${l.id}/move`,
                              { direction: "down" }))}>
                            <ArrowDown className="h-4 w-4" aria-hidden /></button>
                          <button type="button" aria-label="Edit lesson"
                            className="text-[#47617f] hover:text-[#0077e6]"
                            onClick={() => {
                              const title = window.prompt("Lesson title", l.title);
                              if (title) {
                                run.mutate(() => patch(
                                  `/courses/${courseId}/lessons/${l.id}`,
                                  { title }));
                              }
                            }}>
                            <Pencil className="h-4 w-4" aria-hidden /></button>
                          <button type="button" aria-label="Delete lesson"
                            className="text-[#47617f] hover:text-red-700"
                            onClick={() => {
                              if (window.confirm(`Delete lesson "${l.title}"?`)) {
                                run.mutate(() => del(
                                  `/courses/${courseId}/lessons/${l.id}`));
                              }
                            }}>
                            <Trash2 className="h-4 w-4" aria-hidden /></button>
                        </li>
                      ))}
                      {m.lessons.length === 0 && (
                        <li className="text-sm text-[#5B7290]">
                          No lessons in this module yet.</li>)}
                    </ul>
                    <details className="mt-3 rounded-xl bg-white p-3">
                      <summary className="cursor-pointer text-sm font-semibold text-[#0077e6]">
                        Add a lesson to this module</summary>
                      <div className="mt-3 grid gap-3 sm:grid-cols-2">
                        <Field label="Lesson title">
                          <Input value={lf.title} aria-label="Lesson title"
                            onChange={(e) => setLesson(m.id,
                              { title: e.target.value })} />
                        </Field>
                        <Field label="Lesson type">
                          <Select value={lf.lesson_type} aria-label="Lesson type"
                            onChange={(e) => setLesson(m.id,
                              { lesson_type: e.target.value })}>
                            <option value="text">Text</option>
                            <option value="video">Video</option>
                            <option value="pdf">PDF</option>
                            <option value="presentation">Presentation</option>
                            <option value="external">External link</option>
                            <option value="file">File</option>
                          </Select>
                        </Field>
                        {lf.lesson_type === "video" && (
                          <Field label="Video URL (YouTube, Vimeo or https .mp4)">
                            <Input value={lf.video_url} aria-label="Video URL"
                              onChange={(e) => setLesson(m.id,
                                { video_url: e.target.value })}
                              placeholder="https://www.youtube.com/watch?v=…" />
                          </Field>
                        )}
                        {(lf.lesson_type === "external"
                          || lf.lesson_type === "file"
                          || lf.lesson_type === "presentation") && (
                          <Field label="External URL (https)">
                            <Input value={lf.external_url}
                              aria-label="External URL"
                              onChange={(e) => setLesson(m.id,
                                { external_url: e.target.value })} />
                          </Field>
                        )}
                        <Field label="Duration (minutes)">
                          <Input type="number" min={1} max={600}
                            value={lf.duration_minutes}
                            aria-label="Lesson duration"
                            onChange={(e) => setLesson(m.id,
                              { duration_minutes: e.target.value })} />
                        </Field>
                        <label className="flex items-center gap-2 self-end text-sm">
                          <input type="checkbox" checked={lf.is_preview}
                            onChange={(e) => setLesson(m.id,
                              { is_preview: e.target.checked })} />
                          Free preview lesson
                        </label>
                      </div>
                      <Field label="Lesson content (text)">
                        <Textarea value={lf.content} rows={4}
                          aria-label="Lesson content"
                          onChange={(e) => setLesson(m.id,
                            { content: e.target.value })}
                          placeholder="Write the lesson content…" />
                      </Field>
                      <Button className="mt-3"
                        disabled={lf.title.trim().length < 2 || run.isPending}
                        onClick={() => run.mutate(async () => {
                          await post(
                            `/courses/${courseId}/modules/${m.id}/lessons`, {
                              title: lf.title,
                              lesson_type: lf.lesson_type,
                              content: lf.content || null,
                              video_url: lf.video_url || null,
                              external_url: lf.external_url || null,
                              duration_minutes:
                                Number(lf.duration_minutes) || 15,
                              is_preview: lf.is_preview,
                            });
                          setLessonForms((f) => ({ ...f,
                            [m.id]: { ...lf, title: "", content: "",
                              video_url: "", external_url: "" } }));
                          setMsg("Lesson added.");
                        })}>
                        <PlusCircle className="h-4 w-4" aria-hidden /> Add lesson
                      </Button>
                    </details>
                  </section>
                );
              })}
            </div>
          )}
      </QueryState>

      <section className="rounded-2xl border border-[#DCE8F7] p-4">
        <h3 className="font-bold text-[#0a2540]">Course / lesson materials</h3>
        <p className="text-sm text-[#47617f]">
          PDF, image, presentation or document files (max size enforced by the
          server). Downloads require enrolment.</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <Field label="Material title">
            <Input value={materialTitle} aria-label="Material title"
              onChange={(e) => setMaterialTitle(e.target.value)} />
          </Field>
          <Field label="Attach to">
            <Select value={materialLesson} aria-label="Attach material to"
              onChange={(e) => setMaterialLesson(e.target.value)}>
              <option value="">Whole course</option>
              {(q.data?.modules ?? []).flatMap((m) => m.lessons).map((l) => (
                <option key={l.id} value={l.id}>{l.title}</option>))}
            </Select>
          </Field>
          <Field label="File">
            <Input type="file" aria-label="Material file"
              onChange={(e) => setMaterialFile(e.target.files?.[0] ?? null)} />
          </Field>
        </div>
        <Button className="mt-3" variant="outline"
          disabled={!materialTitle.trim() || !materialFile || run.isPending}
          onClick={() => run.mutate(async () => {
            const fd = new FormData();
            fd.append("title", materialTitle);
            fd.append("file", materialFile!);
            await lms(materialLesson
              ? `/courses/${courseId}/lessons/${materialLesson}/materials`
              : `/courses/${courseId}/materials`,
            { method: "POST", body: fd });
            setMaterialTitle(""); setMaterialFile(null);
            setMsg("Material uploaded.");
          })}>
          <Upload className="h-4 w-4" aria-hidden /> Upload material
        </Button>
        {!!q.data?.course_materials?.length && (
          <ul className="mt-3 space-y-2">
            {q.data.course_materials.map((m) => (
              <MaterialRow key={m.id} material={m} />))}
          </ul>
        )}
      </section>
    </div>
  );
}

/* --------------------------------------------------------- students roster */

export function StudentsRoster({ courseId }: { courseId: string }) {
  const q = useQuery({
    queryKey: ["lms-course-students", courseId],
    queryFn: () => lms<{ items: {
      student_id: string; full_name?: string | null; email?: string | null;
      status: string; enrolled_at: string;
      progress: { percent: number; completed_lessons: number;
        total_lessons: number };
    }[] }>(`/courses/${courseId}/students`),
    retry: 1,
  });
  return (
    <QueryState q={q}>
      {(d) => d.items.length === 0
        ? <EmptyNote>No students enrolled yet.</EmptyNote>
        : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-sm">
              <thead>
                <tr className="border-b border-[#EFF6FF] text-[#5B7290]">
                  <th className="py-2 pr-3 font-semibold">Student</th>
                  <th className="py-2 pr-3 font-semibold">Status</th>
                  <th className="py-2 pr-3 font-semibold">Enrolled</th>
                  <th className="py-2 font-semibold">Progress</th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((s) => (
                  <tr key={s.student_id} className="border-b border-[#F5F9FF]">
                    <td className="py-2.5 pr-3">
                      <span className="block font-semibold text-[#0a2540]">
                        {s.full_name ?? "Student"}</span>
                      <span className="block text-xs text-[#5B7290]">{s.email}</span>
                    </td>
                    <td className="py-2.5 pr-3"><StatusPill status={s.status} /></td>
                    <td className="py-2.5 pr-3">{fmtDate(s.enrolled_at)}</td>
                    <td className="min-w-36 py-2.5">
                      <ProgressBar percent={s.progress.percent}
                        label={`${s.progress.completed_lessons}/${s.progress.total_lessons} lessons`} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </QueryState>
  );
}

/* ------------------------------------------------------------- live classes */

function AttendanceRoster({ liveId }: { liveId: string }) {
  const qc = useQueryClient();
  const [markOverrides, setMarkOverrides] =
    useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-attendance", liveId],
    queryFn: () => lms<{
      items: { student_id: string; full_name?: string | null;
        status?: string | null; join_events: number }[];
      summary: Record<string, number>; unmarked: number;
    }>(`/live-classes/${liveId}/attendance`),
    retry: 1,
  });
  const marks: Record<string, string> = {
    ...Object.fromEntries((q.data?.items ?? [])
      .filter((i) => i.status)
      .map((i) => [i.student_id, i.status!])),
    ...markOverrides,
  };
  const setMarks = (next: Record<string, string> |
    ((m: Record<string, string>) => Record<string, string>)) =>
    setMarkOverrides(typeof next === "function" ? next(marks) : next);
  const save = useMutation({
    mutationFn: () => put(`/live-classes/${liveId}/attendance`, {
      records: Object.entries(marks).map(([student_id, status]) =>
        ({ student_id, status })),
    }),
    onSuccess: () => {
      setErr(null); setMsg("Attendance saved.");
      void qc.invalidateQueries({ queryKey: ["lms-attendance", liveId] });
    },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <div className="mt-3 rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
      <h4 className="font-bold text-[#0a2540]">Attendance roster</h4>
      <p className="text-xs text-[#5B7290]">
        Join clicks are evidence only — attendance counts only what you mark.
      </p>
      {msg && <div className="mt-2"><Notice tone="success">{msg}</Notice></div>}
      {err && <div className="mt-2"><Notice tone="error">{err}</Notice></div>}
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No enrolled students to mark.</EmptyNote>
          : (
            <>
              <p className="mt-2 text-sm text-[#47617f]">
                Present {d.summary.present ?? 0} · Late {d.summary.late ?? 0}
                {" "}· Absent {d.summary.absent ?? 0} · Excused{" "}
                {d.summary.excused ?? 0} · Unmarked {d.unmarked}
              </p>
              <ul className="mt-3 space-y-2">
                {d.items.map((s) => (
                  <li key={s.student_id}
                    className="flex flex-wrap items-center gap-3 rounded-xl bg-white px-3 py-2 text-sm">
                    <span className="min-w-0 flex-1 truncate font-medium">
                      {s.full_name ?? "Student"}
                      <span className="ml-2 text-xs text-[#5B7290]">
                        {s.join_events} join event(s)</span>
                    </span>
                    <span className="flex flex-wrap gap-1">
                      {(["present", "late", "absent", "excused"] as const)
                        .map((status) => (
                          <button key={status} type="button"
                            aria-pressed={marks[s.student_id] === status}
                            onClick={() => setMarks((m) => ({
                              ...m, [s.student_id]: status }))}
                            className={`rounded-full px-3 py-1 text-xs font-bold capitalize transition ${
                              marks[s.student_id] === status
                                ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                                : "bg-[#EFF6FF] text-[#47617f] hover:bg-[#dbeafe]"}`}>
                            {status}
                          </button>
                        ))}
                    </span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button variant="outline"
                  onClick={() => setMarks(Object.fromEntries(
                    d.items.map((i) => [i.student_id, "present"])))}>
                  Mark all present</Button>
                <Button disabled={Object.keys(marks).length === 0
                  || save.isPending} onClick={() => save.mutate()}>
                  <CheckCircle2 className="h-4 w-4" aria-hidden />
                  {save.isPending ? "Saving…" : "Save attendance"}
                </Button>
              </div>
            </>
          )}
      </QueryState>
    </div>
  );
}

export function LiveManager({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    title: "", description: "", starts_at: "", duration_minutes: "60",
    timezone: "Asia/Karachi", participant_url: "", host_url: "",
  });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rosterFor, setRosterFor] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-course-live", courseId],
    queryFn: () => lms<{ items: LiveClass[] }>(
      `/courses/${courseId}/live-classes`),
    retry: 1,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["lms-course-live", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-teacher-live"] });
    void qc.invalidateQueries({ queryKey: ["lms-teacher-dashboard"] });
  };
  const run = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { setErr(null); refresh(); },
    onError: (e: Error) => setErr(e.message),
  });
  const set = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }));
  return (
    <div className="space-y-5">
      <ProviderBanner />
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <section className="rounded-2xl border border-[#DCE8F7] p-4">
        <h3 className="font-bold text-[#0a2540]">Schedule a live class</h3>
        <p className="text-sm text-[#47617f]">
          Paste your Zoom, Google Meet or Teams link. Students join through
          that external provider; SkillBridge never fakes a meeting link.
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Title">
            <Input value={form.title} aria-label="Live class title"
              onChange={(e) => set("title", e.target.value)} />
          </Field>
          <Field label="Starts at">
            <Input type="datetime-local" value={form.starts_at}
              aria-label="Live class start"
              onChange={(e) => set("starts_at", e.target.value)} />
          </Field>
          <Field label="Duration (minutes)">
            <Input type="number" min={5} max={600}
              value={form.duration_minutes} aria-label="Duration minutes"
              onChange={(e) => set("duration_minutes", e.target.value)} />
          </Field>
          <Field label="Timezone (IANA)">
            <Input value={form.timezone} aria-label="Timezone"
              onChange={(e) => set("timezone", e.target.value)} />
          </Field>
          <Field label="Participant meeting URL">
            <Input value={form.participant_url}
              aria-label="Participant meeting URL"
              onChange={(e) => set("participant_url", e.target.value)}
              placeholder="https://meet.google.com/…" />
          </Field>
          <Field label="Host URL (optional, teacher only)">
            <Input value={form.host_url} aria-label="Host URL"
              onChange={(e) => set("host_url", e.target.value)} />
          </Field>
        </div>
        <Field label="Description">
          <Textarea value={form.description} rows={2}
            aria-label="Live class description"
            onChange={(e) => set("description", e.target.value)} />
        </Field>
        <Button className="mt-3"
          disabled={form.title.trim().length < 3 || !form.starts_at
            || !form.participant_url.trim() || run.isPending}
          onClick={() => run.mutate(async () => {
            await post(`/courses/${courseId}/live-classes`, {
              title: form.title, description: form.description || null,
              starts_at: fromLocalInput(form.starts_at),
              duration_minutes: Number(form.duration_minutes) || 60,
              timezone: form.timezone, provider_type: "external_link",
              participant_url: form.participant_url,
              host_url: form.host_url || null,
            });
            setForm({ ...form, title: "", description: "",
              participant_url: "", host_url: "" });
            setMsg("Live class scheduled. Enrolled students were notified.");
          })}>
          <Video className="h-4 w-4" aria-hidden /> Schedule live class
        </Button>
      </section>

      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No live classes scheduled for this course.</EmptyNote>
          : (
            <div className="space-y-4">
              {d.items.map((live) => (
                <div key={live.id}>
                  <LiveClassCard live={live} role="TEACHER" />
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button variant="outline"
                      onClick={() => setRosterFor(
                        rosterFor === live.id ? null : live.id)}>
                      <Users className="h-4 w-4" aria-hidden />
                      {rosterFor === live.id ? "Hide roster" : "Attendance roster"}
                    </Button>
                    {live.state !== "cancelled" && live.state !== "ended" && (
                      <>
                        <Button variant="outline" disabled={run.isPending}
                          onClick={() => run.mutate(async () => {
                            const when = window.prompt(
                              "New start (YYYY-MM-DDTHH:MM)",
                              toLocalInput(live.starts_at));
                            if (when) {
                              await patch(`/live-classes/${live.id}`,
                                { starts_at: fromLocalInput(when) });
                              setMsg("Live class rescheduled; students notified.");
                            }
                          })}>
                          <CalendarClock className="h-4 w-4" aria-hidden />
                          Reschedule</Button>
                        <Button variant="outline" disabled={run.isPending}
                          onClick={() => run.mutate(async () => {
                            await post(`/live-classes/${live.id}/start`);
                            setMsg("Class marked started.");
                          })}>Start</Button>
                        <Button variant="outline" disabled={run.isPending}
                          onClick={() => run.mutate(async () => {
                            await post(`/live-classes/${live.id}/end`);
                            setMsg("Class marked ended.");
                          })}>End</Button>
                        <Button variant="ghost" disabled={run.isPending}
                          onClick={() => {
                            if (window.confirm("Cancel this live class?")) {
                              run.mutate(async () => {
                                await post(`/live-classes/${live.id}/cancel`);
                                setMsg("Live class cancelled.");
                              });
                            }
                          }}>Cancel class</Button>
                      </>
                    )}
                    {live.state === "ended" && (
                      <Button variant="outline" disabled={run.isPending}
                        onClick={() => run.mutate(async () => {
                          const url = window.prompt("Recording URL (https)",
                            live.recording_url ?? "");
                          if (url) {
                            await put(`/live-classes/${live.id}/recording`,
                              { recording_url: url });
                            setMsg("Recording link saved.");
                          }
                        })}>Set recording</Button>
                    )}
                  </div>
                  {rosterFor === live.id && (
                    <AttendanceRoster liveId={live.id} />)}
                </div>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* ------------------------------------------------------------ assignments */

function SubmissionsPanel({ assignment }: { assignment: Assignment }) {
  const qc = useQueryClient();
  const [drafts, setDrafts] = useState<Record<string,
    { marks: string; feedback: string }>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-submissions", assignment.id],
    queryFn: () => lms<{
      items: Submission[];
      summary: Record<string, number>;
    }>(`/assignments/${assignment.id}/submissions`),
    retry: 1,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["lms-submissions", assignment.id] });
    void qc.invalidateQueries({ queryKey: ["lms-teacher-dashboard"] });
  };
  const run = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { setErr(null); refresh(); },
    onError: (e: Error) => setErr(e.message),
  });
  const draft = (id: string) => drafts[id] ?? { marks: "", feedback: "" };
  return (
    <div className="mt-3 rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
      <h4 className="font-bold text-[#0a2540]">
        Submissions — {assignment.title}</h4>
      {msg && <div className="mt-2"><Notice tone="success">{msg}</Notice></div>}
      {err && <div className="mt-2"><Notice tone="error">{err}</Notice></div>}
      <QueryState q={q}>
        {(d) => (
          <>
            <p className="mt-1 text-sm text-[#47617f]">
              Enrolled {d.summary.enrolled ?? 0} · Submitted{" "}
              {d.summary.submitted ?? 0} · Pending {d.summary.pending ?? 0}
              {" "}· Late {d.summary.late ?? 0} · Evaluated{" "}
              {d.summary.evaluated ?? 0}
            </p>
            {d.items.length === 0
              ? <EmptyNote>No submissions yet.</EmptyNote>
              : (
                <div className="mt-3 space-y-3">
                  {d.items.map((s) => (
                    <article key={s.id} className="rounded-xl bg-white p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="font-semibold text-[#0a2540]">
                          {s.student_name ?? "Student"}
                          <span className="ml-2 text-xs font-normal text-[#5B7290]">
                            {fmtDateTime(s.submitted_at)}
                            {s.is_late ? " · late" : ""}</span>
                        </p>
                        <StatusPill status={s.display_status} />
                      </div>
                      {s.text_body && (
                        <p className="mt-2 whitespace-pre-wrap rounded-lg bg-[#F5F9FF] p-3 text-sm">
                          {s.text_body}</p>)}
                      {s.has_file && (
                        <Button variant="outline" className="mt-2"
                          onClick={() => downloadFile(s.download_url ?? "",
                            s.original_filename ?? "submission")
                            .catch((e: Error) => setErr(e.message))}>
                          <Download className="h-4 w-4" aria-hidden />
                          {s.original_filename}
                        </Button>
                      )}
                      {s.status === "evaluated" ? (
                        <p className="mt-2 text-sm font-semibold text-emerald-800">
                          Marks {s.marks} / {assignment.max_marks}
                          {s.feedback ? ` — ${s.feedback}` : ""}
                        </p>
                      ) : (
                        <div className="mt-3 grid gap-2 sm:grid-cols-[8rem_1fr_auto]">
                          <Input type="number" min={0}
                            max={assignment.max_marks}
                            placeholder={`Marks / ${assignment.max_marks}`}
                            aria-label="Marks"
                            value={draft(s.id).marks}
                            onChange={(e) => setDrafts((x) => ({ ...x,
                              [s.id]: { ...draft(s.id),
                                marks: e.target.value } }))} />
                          <Input placeholder="Feedback (optional)"
                            aria-label="Feedback"
                            value={draft(s.id).feedback}
                            onChange={(e) => setDrafts((x) => ({ ...x,
                              [s.id]: { ...draft(s.id),
                                feedback: e.target.value } }))} />
                          <span className="flex flex-wrap gap-2">
                            <Button disabled={!draft(s.id).marks
                              || run.isPending}
                              onClick={() => run.mutate(async () => {
                                await post(
                                  `/submissions/${s.id}/evaluate`, {
                                    marks: Number(draft(s.id).marks),
                                    feedback: draft(s.id).feedback || null,
                                  });
                                setMsg("Submission evaluated. Student notified.");
                              })}>
                              Evaluate</Button>
                            <Button variant="outline" disabled={run.isPending}
                              onClick={() => run.mutate(() => post(
                                `/submissions/${s.id}/under-review`))}>
                              Under review</Button>
                            <Button variant="ghost"
                              disabled={!draft(s.id).feedback || run.isPending}
                              onClick={() => run.mutate(async () => {
                                await post(
                                  `/submissions/${s.id}/request-revision`,
                                  { feedback: draft(s.id).feedback });
                                setMsg("Revision requested.");
                              })}>
                              Request revision</Button>
                          </span>
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              )}
          </>
        )}
      </QueryState>
    </div>
  );
}

export function AssignmentsManager({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    title: "", instructions: "", deadline: "", max_marks: "100",
    submission_type: "either", allowed_formats: "txt, pdf",
    allow_update_before_deadline: true, publish: true,
  });
  const [openId, setOpenId] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-course-assignments", courseId],
    queryFn: () => lms<{ items: Assignment[] }>(
      `/courses/${courseId}/assignments`),
    retry: 1,
  });
  const refresh = () => {
    void qc.invalidateQueries(
      { queryKey: ["lms-course-assignments", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-teacher-dashboard"] });
  };
  const run = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { setErr(null); refresh(); },
    onError: (e: Error) => setErr(e.message),
  });
  const set = (k: string, v: string | boolean) =>
    setForm((f) => ({ ...f, [k]: v }));
  return (
    <div className="space-y-5">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <section className="rounded-2xl border border-[#DCE8F7] p-4">
        <h3 className="font-bold text-[#0a2540]">Create assignment</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Title">
            <Input value={form.title} aria-label="Assignment title"
              onChange={(e) => set("title", e.target.value)} />
          </Field>
          <Field label="Deadline">
            <Input type="datetime-local" value={form.deadline}
              aria-label="Assignment deadline"
              onChange={(e) => set("deadline", e.target.value)} />
          </Field>
          <Field label="Max marks">
            <Input type="number" min={1} value={form.max_marks}
              aria-label="Max marks"
              onChange={(e) => set("max_marks", e.target.value)} />
          </Field>
          <Field label="Submission type">
            <Select value={form.submission_type} aria-label="Submission type"
              onChange={(e) => set("submission_type", e.target.value)}>
              <option value="either">Text or file</option>
              <option value="text">Text only</option>
              <option value="file">File only</option>
            </Select>
          </Field>
          <Field label="Allowed file formats (comma separated)">
            <Input value={form.allowed_formats} aria-label="Allowed formats"
              onChange={(e) => set("allowed_formats", e.target.value)} />
          </Field>
          <div className="flex flex-col justify-end gap-2 text-sm">
            <label className="flex items-center gap-2">
              <input type="checkbox"
                checked={form.allow_update_before_deadline}
                onChange={(e) => set("allow_update_before_deadline",
                  e.target.checked)} />
              Allow updates before deadline
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={form.publish}
                onChange={(e) => set("publish", e.target.checked)} />
              Publish immediately
            </label>
          </div>
        </div>
        <Field label="Instructions">
          <Textarea value={form.instructions} rows={3}
            aria-label="Assignment instructions"
            onChange={(e) => set("instructions", e.target.value)} />
        </Field>
        <Button className="mt-3"
          disabled={form.title.trim().length < 3
            || form.instructions.trim().length < 3 || !form.deadline
            || run.isPending}
          onClick={() => run.mutate(async () => {
            await post(`/courses/${courseId}/assignments`, {
              title: form.title, instructions: form.instructions,
              deadline: fromLocalInput(form.deadline),
              max_marks: Number(form.max_marks) || 100,
              submission_type: form.submission_type,
              allowed_formats: form.allowed_formats.split(",")
                .map((s) => s.trim().replace(/^\./, "")).filter(Boolean),
              allow_update_before_deadline:
                form.allow_update_before_deadline,
              publish: form.publish,
            });
            setForm({ ...form, title: "", instructions: "" });
            setMsg("Assignment created.");
          })}>
          <PlusCircle className="h-4 w-4" aria-hidden /> Create assignment
        </Button>
      </section>

      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No assignments yet for this course.</EmptyNote>
          : (
            <div className="space-y-3">
              {d.items.map((a) => (
                <div key={a.id}>
                  <article className="sb-card flex flex-wrap items-center gap-3 p-4">
                    <div className="min-w-0 flex-1">
                      <p className="flex flex-wrap items-center gap-2 font-bold text-[#0a2540]">
                        {a.title} <StatusPill status={a.status} />
                        <DemoBadge isDemo={a.is_demo} /></p>
                      <p className="text-sm text-[#47617f]">
                        Due {fmtDateTime(a.deadline)} · max {a.max_marks} marks
                      </p>
                    </div>
                    <Button variant="outline"
                      onClick={() => setOpenId(openId === a.id ? null : a.id)}>
                      {openId === a.id ? "Hide submissions" : "Submissions"}
                    </Button>
                    {a.status !== "published" ? (
                      <Button disabled={run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/assignments/${a.id}/publish`))}>Publish</Button>
                    ) : (
                      <Button variant="ghost" disabled={run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/assignments/${a.id}/unpublish`))}>Unpublish</Button>
                    )}
                    <Button variant="ghost" aria-label="Delete assignment"
                      onClick={() => {
                        if (window.confirm(`Delete "${a.title}"?`)) {
                          run.mutate(() => del(`/assignments/${a.id}`));
                        }
                      }}>
                      <Trash2 className="h-4 w-4" aria-hidden /></Button>
                  </article>
                  {openId === a.id && <SubmissionsPanel assignment={a} />}
                </div>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* ---------------------------------------------------------------- quizzes */

interface QuestionDraft {
  prompt: string; question_type: string; options: string;
  correct_option_index: string; correct_answer_text: string;
  explanation: string; points: string;
}
const blankQuestion = (): QuestionDraft => ({
  prompt: "", question_type: "mcq", options: "", correct_option_index: "0",
  correct_answer_text: "", explanation: "", points: "1",
});

function GradingQueue({ quiz }: { quiz: Quiz }) {
  const qc = useQueryClient();
  const [drafts, setDrafts] = useState<Record<string,
    { points: string; feedback: string }>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-grading-queue", quiz.id],
    queryFn: () => lms<{ items: {
      attempt_id: string; student_id: string; student_name?: string;
      submitted_at?: string;
      answers: { question_id: string; prompt?: string;
        text_answer?: string | null; reference_answer?: string | null;
        points?: number; awarded_points?: number | null }[];
    }[] }>(`/quizzes/${quiz.id}/grading-queue`),
    retry: 1,
  });
  const grade = useMutation({
    mutationFn: (attemptId: string) => post(
      `/quiz-attempts/${attemptId}/grade`, {
        grades: Object.entries(drafts)
          .filter(([k]) => k.startsWith(`${attemptId}:`))
          .map(([k, v]) => ({
            question_id: k.split(":")[1],
            awarded_points: Number(v.points) || 0,
            feedback: v.feedback || null,
          })),
      }),
    onSuccess: () => {
      setErr(null); setMsg("Grades saved.");
      void qc.invalidateQueries({ queryKey: ["lms-grading-queue", quiz.id] });
      void qc.invalidateQueries({ queryKey: ["lms-teacher-dashboard"] });
    },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <div className="mt-3 rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
      <h4 className="font-bold text-[#0a2540]">
        Manual grading queue — {quiz.title}</h4>
      {msg && <div className="mt-2"><Notice tone="success">{msg}</Notice></div>}
      {err && <div className="mt-2"><Notice tone="error">{err}</Notice></div>}
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No attempts waiting for manual grading.</EmptyNote>
          : (
            <div className="mt-3 space-y-3">
              {d.items.map((item) => (
                <article key={item.attempt_id}
                  className="rounded-xl bg-white p-4">
                  <p className="font-semibold text-[#0a2540]">
                    {item.student_name ?? "Student"}
                    <span className="ml-2 text-xs font-normal text-[#5B7290]">
                      {fmtDateTime(item.submitted_at)}</span>
                  </p>
                  {item.answers.map((a) => {
                    const key = `${item.attempt_id}:${a.question_id}`;
                    const draft = drafts[key] ?? { points: "", feedback: "" };
                    return (
                      <div key={a.question_id}
                        className="mt-3 rounded-lg bg-[#F5F9FF] p-3 text-sm">
                        <p className="font-semibold">{a.prompt}</p>
                        <p className="mt-1">
                          <strong>Student answer:</strong>{" "}
                          {a.text_answer || "(blank)"}</p>
                        {a.reference_answer && (
                          <p className="mt-1 text-[#47617f]">
                            <strong>Reference:</strong> {a.reference_answer}</p>)}
                        <div className="mt-2 grid gap-2 sm:grid-cols-[9rem_1fr]">
                          <Input type="number" min={0}
                            max={a.points ?? undefined}
                            placeholder={`Points / ${a.points ?? "?"}`}
                            aria-label="Awarded points" value={draft.points}
                            onChange={(e) => setDrafts((x) => ({ ...x,
                              [key]: { ...draft, points: e.target.value } }))} />
                          <Input placeholder="Feedback (optional)"
                            aria-label="Grader feedback" value={draft.feedback}
                            onChange={(e) => setDrafts((x) => ({ ...x,
                              [key]: { ...draft,
                                feedback: e.target.value } }))} />
                        </div>
                      </div>
                    );
                  })}
                  <Button className="mt-3" disabled={grade.isPending}
                    onClick={() => grade.mutate(item.attempt_id)}>
                    Save grades for this attempt</Button>
                </article>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

export function QuizzesManager({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    title: "", description: "", duration_minutes: "30", max_attempts: "3",
    pass_percent: "50", results_visibility: "immediate", publish: true,
    available_from: "", available_until: "",
  });
  const [questions, setQuestions] = useState<QuestionDraft[]>([blankQuestion()]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-course-quizzes", courseId],
    queryFn: () => lms<{ items: Quiz[] }>(`/courses/${courseId}/quizzes`),
    retry: 1,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["lms-course-quizzes", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-teacher-dashboard"] });
  };
  const run = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { setErr(null); refresh(); },
    onError: (e: Error) => setErr(e.message),
  });
  const set = (k: string, v: string | boolean) =>
    setForm((f) => ({ ...f, [k]: v }));
  const setQ = (i: number, patchObj: Partial<QuestionDraft>) =>
    setQuestions((qs) => qs.map((x, j) => (j === i ? { ...x, ...patchObj } : x)));

  return (
    <div className="space-y-5">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <section className="rounded-2xl border border-[#DCE8F7] p-4">
        <h3 className="font-bold text-[#0a2540]">Create quiz</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Title">
            <Input value={form.title} aria-label="Quiz title"
              onChange={(e) => set("title", e.target.value)} />
          </Field>
          <Field label="Duration (minutes)">
            <Input type="number" min={1} value={form.duration_minutes}
              aria-label="Quiz duration"
              onChange={(e) => set("duration_minutes", e.target.value)} />
          </Field>
          <Field label="Max attempts">
            <Input type="number" min={1} max={20} value={form.max_attempts}
              aria-label="Max attempts"
              onChange={(e) => set("max_attempts", e.target.value)} />
          </Field>
          <Field label="Pass percent">
            <Input type="number" min={0} max={100} value={form.pass_percent}
              aria-label="Pass percent"
              onChange={(e) => set("pass_percent", e.target.value)} />
          </Field>
          <Field label="Results visibility">
            <Select value={form.results_visibility}
              aria-label="Results visibility"
              onChange={(e) => set("results_visibility", e.target.value)}>
              <option value="immediate">Immediate</option>
              <option value="after_grading">After grading</option>
              <option value="hidden">Hidden</option>
            </Select>
          </Field>
          <Field label="Available from (optional)">
            <Input type="datetime-local" value={form.available_from}
              aria-label="Available from"
              onChange={(e) => set("available_from", e.target.value)} />
          </Field>
          <Field label="Available until (optional)">
            <Input type="datetime-local" value={form.available_until}
              aria-label="Available until"
              onChange={(e) => set("available_until", e.target.value)} />
          </Field>
          <label className="flex items-center gap-2 self-end text-sm">
            <input type="checkbox" checked={form.publish}
              onChange={(e) => set("publish", e.target.checked)} />
            Publish immediately
          </label>
        </div>
        <Field label="Description">
          <Textarea value={form.description} rows={2}
            aria-label="Quiz description"
            onChange={(e) => set("description", e.target.value)} />
        </Field>

        <h4 className="mt-4 font-bold text-[#0a2540]">Questions</h4>
        <div className="mt-2 space-y-3">
          {questions.map((qq, i) => (
            <div key={i} className="rounded-xl bg-[#F5F9FF] p-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label={`Question ${i + 1}`}>
                  <Input value={qq.prompt} aria-label={`Question ${i + 1} prompt`}
                    onChange={(e) => setQ(i, { prompt: e.target.value })} />
                </Field>
                <Field label="Type">
                  <Select value={qq.question_type} aria-label="Question type"
                    onChange={(e) => setQ(i,
                      { question_type: e.target.value })}>
                    <option value="mcq">Multiple choice</option>
                    <option value="true_false">True / false</option>
                    <option value="short_answer">Short answer</option>
                  </Select>
                </Field>
                {qq.question_type === "mcq" && (
                  <>
                    <Field label="Options (one per line)">
                      <Textarea value={qq.options} rows={4}
                        aria-label="Options, one per line"
                        onChange={(e) => setQ(i, { options: e.target.value })}
                        placeholder={"Option A\nOption B\nOption C"} />
                    </Field>
                    <Field label="Correct option number (1 = first)">
                      <Input type="number" min={1}
                        aria-label="Correct option number"
                        value={String(Number(qq.correct_option_index) + 1)}
                        onChange={(e) => setQ(i, {
                          correct_option_index:
                            String(Math.max(0, Number(e.target.value) - 1)) })} />
                    </Field>
                  </>
                )}
                {qq.question_type === "true_false" && (
                  <Field label="Correct answer">
                    <Select value={qq.correct_option_index}
                      aria-label="Correct true false answer"
                      onChange={(e) => setQ(i,
                        { correct_option_index: e.target.value })}>
                      <option value="0">True</option>
                      <option value="1">False</option>
                    </Select>
                  </Field>
                )}
                {qq.question_type === "short_answer" && (
                  <Field label="Reference answer (for grading)">
                    <Input value={qq.correct_answer_text}
                      aria-label="Reference answer"
                      onChange={(e) => setQ(i,
                        { correct_answer_text: e.target.value })} />
                  </Field>
                )}
                <Field label="Points">
                  <Input type="number" min={1} max={100} value={qq.points}
                    aria-label="Question points"
                    onChange={(e) => setQ(i, { points: e.target.value })} />
                </Field>
                <Field label="Explanation (optional)">
                  <Input value={qq.explanation} aria-label="Explanation"
                    onChange={(e) => setQ(i,
                      { explanation: e.target.value })} />
                </Field>
              </div>
              {questions.length > 1 && (
                <Button variant="ghost" className="mt-2"
                  onClick={() => setQuestions(
                    questions.filter((_, j) => j !== i))}>
                  <Trash2 className="h-4 w-4" aria-hidden /> Remove question
                </Button>
              )}
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="outline"
            onClick={() => setQuestions([...questions, blankQuestion()])}>
            <PlusCircle className="h-4 w-4" aria-hidden /> Add question
          </Button>
          <Button disabled={form.title.trim().length < 3
            || questions.some((x) => x.prompt.trim().length < 3)
            || run.isPending}
            onClick={() => run.mutate(async () => {
              await post(`/courses/${courseId}/quizzes`, {
                title: form.title, description: form.description || null,
                duration_minutes: Number(form.duration_minutes) || 30,
                max_attempts: Number(form.max_attempts) || 1,
                pass_percent: Number(form.pass_percent) || 50,
                results_visibility: form.results_visibility,
                available_from: form.available_from
                  ? fromLocalInput(form.available_from) : null,
                available_until: form.available_until
                  ? fromLocalInput(form.available_until) : null,
                publish: form.publish,
                questions: questions.map((x) => ({
                  prompt: x.prompt, question_type: x.question_type,
                  options: x.question_type === "mcq"
                    ? x.options.split("\n").map((s) => s.trim())
                      .filter(Boolean) : [],
                  correct_option_index: x.question_type === "short_answer"
                    ? null : Number(x.correct_option_index),
                  correct_answer_text: x.question_type === "short_answer"
                    ? x.correct_answer_text : null,
                  explanation: x.explanation || null,
                  points: Number(x.points) || 1,
                })),
              });
              setForm({ ...form, title: "", description: "" });
              setQuestions([blankQuestion()]);
              setMsg("Quiz created.");
            })}>
            Create quiz</Button>
        </div>
      </section>

      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No quizzes yet for this course.</EmptyNote>
          : (
            <div className="space-y-3">
              {d.items.map((quiz) => (
                <div key={quiz.id}>
                  <article className="sb-card flex flex-wrap items-center gap-3 p-4">
                    <div className="min-w-0 flex-1">
                      <p className="flex flex-wrap items-center gap-2 font-bold text-[#0a2540]">
                        {quiz.title}
                        <StatusPill status={quiz.is_published
                          ? "published" : "draft"} />
                        <DemoBadge isDemo={quiz.is_demo} /></p>
                      <p className="text-sm text-[#47617f]">
                        {quiz.questions_count} questions ·{" "}
                        {quiz.total_points} points · {quiz.duration_minutes} min
                        {" "}· pass {quiz.pass_percent}%
                      </p>
                    </div>
                    <Button variant="outline"
                      onClick={() => setOpenId(
                        openId === quiz.id ? null : quiz.id)}>
                      {openId === quiz.id ? "Hide grading" : "Grading queue"}
                    </Button>
                    {quiz.is_published ? (
                      <Button variant="ghost" disabled={run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/quizzes/${quiz.id}/unpublish`))}>Unpublish</Button>
                    ) : (
                      <Button disabled={run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/quizzes/${quiz.id}/publish`))}>Publish</Button>
                    )}
                  </article>
                  {openId === quiz.id && <GradingQueue quiz={quiz} />}
                </div>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* ----------------------------------------------------------- announcements */

export function AnnouncementsManager({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-announcements", courseId],
    queryFn: () => lms<{ items: Announcement[] }>(
      `/courses/${courseId}/announcements`),
    retry: 1,
  });
  const refresh = () => void qc.invalidateQueries(
    { queryKey: ["lms-announcements", courseId] });
  const run = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { setErr(null); refresh(); },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <div className="space-y-4">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <section className="rounded-2xl border border-[#DCE8F7] p-4">
        <h3 className="flex items-center gap-2 font-bold text-[#0a2540]">
          <Megaphone className="h-5 w-5 text-[#0077e6]" aria-hidden />
          Post announcement</h3>
        <div className="mt-3 space-y-2">
          <Input value={title} aria-label="Announcement title"
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Announcement title" />
          <Textarea value={body} rows={3} aria-label="Announcement body"
            onChange={(e) => setBody(e.target.value)}
            placeholder="Message for enrolled students…" />
          <Button disabled={title.trim().length < 3 || body.trim().length < 3
            || run.isPending}
            onClick={() => run.mutate(async () => {
              const res = await post<Announcement>(
                `/courses/${courseId}/announcements`, { title, body });
              setTitle(""); setBody("");
              setMsg(`Announcement posted${res.notified_students != null
                ? ` — ${res.notified_students} student(s) notified` : ""}.`);
            })}>
            <Send className="h-4 w-4" aria-hidden /> Post announcement
          </Button>
        </div>
      </section>
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No announcements yet.</EmptyNote>
          : (
            <div className="space-y-3">
              {d.items.map((a) => (
                <article key={a.id}
                  className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h4 className="font-bold text-[#0a2540]">{a.title}</h4>
                      <p className="text-xs text-[#5B7290]">
                        {fmtDateTime(a.created_at)}
                        {a.is_hidden ? " · hidden" : ""}</p>
                    </div>
                    <span className="flex gap-2">
                      <Button variant="ghost" disabled={run.isPending}
                        onClick={() => run.mutate(() => post(
                          `/announcements/${a.id}/${a.is_hidden ? "unhide" : "hide"}`,
                          a.is_hidden ? undefined : {}))}>
                        {a.is_hidden ? "Unhide" : "Hide"}</Button>
                      <Button variant="ghost" aria-label="Delete announcement"
                        onClick={() => run.mutate(
                          () => del(`/announcements/${a.id}`))}>
                        <Trash2 className="h-4 w-4" aria-hidden /></Button>
                    </span>
                  </div>
                  <p className="mt-1 whitespace-pre-wrap text-sm">{a.body}</p>
                </article>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* --------------------------------------------------------------- analytics */

export function AnalyticsPanel({ courseId }: { courseId: string }) {
  const q = useQuery({
    queryKey: ["lms-course-analytics", courseId],
    queryFn: () => lms<CourseAnalytics>(`/courses/${courseId}/analytics`),
    retry: 1,
  });
  return (
    <QueryState q={q}>
      {(a) => (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <StatCard label="Enrolments" icon={Users}
            value={String(a.enrollments)}
            sub={`${a.pending_payment} pending payment`} />
          <StatCard label="Completed" icon={GraduationCap}
            value={String(a.completed)}
            sub={a.completion_rate_percent != null
              ? `${a.completion_rate_percent}% completion rate`
              : "No enrolments yet"} tone="green" />
          <StatCard label="Average quiz score" icon={BarChart3}
            value={a.average_quiz_percent != null
              ? `${a.average_quiz_percent}%` : "—"}
            sub={a.average_quiz_percent != null
              ? "Across submitted attempts" : "No quiz attempts yet"} />
          <StatCard label="Attendance" icon={CheckCircle2}
            value={a.attendance_percent != null
              ? `${a.attendance_percent}%` : "—"}
            sub={a.attendance_percent != null
              ? "Present/late of counted" : "No attendance marked yet"} />
        </div>
      )}
    </QueryState>
  );
}

/* --------------------------------------------------------- manage course */

const MANAGE_TABS = [
  ["details", "Details"], ["curriculum", "Curriculum"],
  ["students", "Students"], ["live", "Live Classes"],
  ["assignments", "Assignments"], ["quizzes", "Quizzes"],
  ["announcements", "Announcements"], ["analytics", "Analytics"],
  ["preview", "Preview"],
] as const;

export function ManageCourse({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<string>("curriculum");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-teacher-course", courseId],
    queryFn: () => lms<Course>(`/courses/${courseId}`), retry: 1,
  });
  const preview = useQuery({
    queryKey: ["lms-course-preview", courseId],
    queryFn: () => lms<Course & {
      publish_problems: string[]; moderation_enabled: boolean;
      teacher_verified: boolean;
    }>(`/courses/${courseId}/preview`),
    enabled: tab === "preview", retry: 1,
  });
  const action = useMutation({
    mutationFn: (verb: string) => post<Course>(
      `/courses/${courseId}/${verb}`),
    onSuccess: (d, verb) => {
      setErr(null);
      setMsg(verb === "publish"
        ? d.lms_status === "pending_approval"
          ? "Submitted for admin approval (moderation is enabled)."
          : "Course published — students can now enrol."
        : "Course unpublished (back to draft).");
      invalidateCourses(qc, courseId);
    },
    onError: (e: Error) => { setMsg(null); setErr(e.message); },
  });
  return (
    <QueryState q={q}>
      {(c) => (
        <div className="space-y-6">
          <section className="sb-navy-bg overflow-hidden rounded-3xl p-6 text-white shadow-[0_18px_40px_rgba(2,11,46,0.35)]">
            <p className="flex flex-wrap items-center gap-2">
              <StatusPill status={c.lms_status} />
              <DemoBadge isDemo={c.is_demo} />
              {c.category && <Badge>{c.category.name}</Badge>}
            </p>
            <h2 className="mt-2 text-2xl font-extrabold">{c.title}</h2>
            <p className="mt-1 max-w-3xl text-sm text-blue-100/90">
              {c.description}</p>
            <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-blue-100">
              <span>{c.lessons_count} lessons · {c.modules_count} modules</span>
              <span>{c.enrolled_count} enrolled</span>
              <span>{c.is_free ? "Free" : pkr(c.price_pkr)}</span>
              <span>{fmtDuration(c.total_duration_minutes)} · {c.language}</span>
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              {c.lms_status !== "published" ? (
                <Button disabled={action.isPending}
                  onClick={() => action.mutate("publish")}>
                  {action.isPending ? "Publishing…" : "Publish course"}
                </Button>
              ) : (
                <Button variant="outline" disabled={action.isPending}
                  onClick={() => action.mutate("unpublish")}>
                  Unpublish</Button>
              )}
              <Link href="/expert/lms"
                className="inline-flex items-center justify-center gap-2 rounded-full border-[1.5px] border-cyan-300/60 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/10">
                All courses</Link>
            </div>
            {c.publish_block_reason && c.lms_status === "draft" && (
              <div className="mt-4">
                <Notice tone="warn">{c.publish_block_reason}</Notice></div>)}
            {c.moderation_note && (
              <div className="mt-4">
                <Notice tone="warn">Moderation: {c.moderation_note}</Notice>
              </div>)}
            {msg && <div className="mt-4"><Notice tone="success">{msg}</Notice></div>}
            {err && <div className="mt-4"><Notice tone="error">{err}</Notice></div>}
          </section>

          <div role="tablist" aria-label="Course management"
            className="flex flex-wrap gap-1 rounded-2xl border border-[#DCE8F7] bg-white p-1.5">
            {MANAGE_TABS.map(([key, label]) => (
              <button key={key} type="button" role="tab"
                aria-selected={tab === key} onClick={() => setTab(key)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  tab === key
                    ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white shadow-[0_4px_14px_rgba(0,144,255,0.4)]"
                    : "text-[#47617f] hover:bg-[#EFF6FF]"}`}>
                {label}
              </button>
            ))}
          </div>

          <SectionCard title={
            MANAGE_TABS.find(([k]) => k === tab)?.[1] ?? "Manage"}>
            {tab === "details" && (
              <div className="space-y-8">
                <CourseForm course={c} />
                <div className="border-t border-[#EFF6FF] pt-6">
                  <CompletionConfigForm courseId={courseId} />
                </div>
              </div>
            )}
            {tab === "curriculum" && <CurriculumBuilder courseId={courseId} />}
            {tab === "students" && <StudentsRoster courseId={courseId} />}
            {tab === "live" && <LiveManager courseId={courseId} />}
            {tab === "assignments" && (
              <AssignmentsManager courseId={courseId} />)}
            {tab === "quizzes" && <QuizzesManager courseId={courseId} />}
            {tab === "announcements" && (
              <AnnouncementsManager courseId={courseId} />)}
            {tab === "analytics" && <AnalyticsPanel courseId={courseId} />}
            {tab === "preview" && (
              <QueryState q={preview}>
                {(p) => (
                  <div className="space-y-4">
                    <p className="flex flex-wrap items-center gap-2 text-sm">
                      <Eye className="h-4 w-4 text-[#0077e6]" aria-hidden />
                      Teacher verified: {p.teacher_verified ? "yes" : "no"}
                      {" "}· Admin moderation:{" "}
                      {p.moderation_enabled ? "enabled" : "disabled"}
                    </p>
                    {p.publish_problems.length > 0 ? (
                      <Notice tone="warn">
                        <strong>Before publishing:</strong>
                        <ul className="mt-1 list-disc pl-5">
                          {p.publish_problems.map((x) => <li key={x}>{x}</li>)}
                        </ul>
                      </Notice>
                    ) : (
                      <Notice tone="success">
                        No publish problems found. This course is ready to
                        publish{!p.teacher_verified
                          ? " once your teacher account is verified" : ""}.
                      </Notice>
                    )}
                    {(p.modules ?? []).map((m, mi) => (
                      <div key={m.id}>
                        <h3 className="font-bold text-[#0a2540]">
                          Module {mi + 1}: {m.title}</h3>
                        <ul className="mt-1 space-y-1 text-sm text-[#47617f]">
                          {m.lessons.map((l) => (
                            <li key={l.id}>
                              {l.title} · {pretty(l.lesson_type)} ·{" "}
                              {l.duration_minutes} min
                              {l.is_preview ? " · preview" : ""}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                    <AnnouncementsList courseId={courseId} />
                  </div>
                )}
              </QueryState>
            )}
          </SectionCard>
        </div>
      )}
    </QueryState>
  );
}

/* ------------------------------------------- standalone teacher LMS pages */

function CoursePickerPage({ title, subtitle, children }: {
  title: string; subtitle: string;
  children: (courseId: string) => React.ReactNode;
}) {
  const q = useMyCourses();
  const [courseId, setCourseId] = useState("");
  const courses = q.data?.items ?? [];
  const active = courseId || courses[0]?.id || "";
  return (
    <SectionCard title={title} subtitle={subtitle}
      action={<Link href="/expert/lms/courses/new" className={primaryLinkCls}>
        <PlusCircle className="h-4 w-4" aria-hidden /> Create course</Link>}>
      {q.isLoading ? <Spinner label="Loading your courses…" />
        : q.isError
          ? <Notice tone="error">{(q.error as Error).message}</Notice>
          : courses.length === 0
            ? <EmptyNote>
                Create a course first, then manage it here.{" "}
                <Link href="/expert/lms/courses/new"
                  className="font-semibold text-[#0077e6] hover:underline">
                  Create course</Link>
              </EmptyNote>
            : (
              <div className="space-y-5">
                <Field label="Course">
                  <Select value={active} aria-label="Course"
                    onChange={(e) => setCourseId(e.target.value)}>
                    {courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title} ({pretty(c.lms_status)})
                      </option>
                    ))}
                  </Select>
                </Field>
                {active && children(active)}
              </div>
            )}
    </SectionCard>
  );
}

export function TeacherLiveClasses() {
  const all = useQuery({
    queryKey: ["lms-teacher-live"],
    queryFn: () => lms<{ items: LiveClass[] }>("/my-live-classes"), retry: 1,
  });
  return (
    <div className="space-y-6">
      <SectionCard title="My Live Classes"
        subtitle="Every class you host, across your courses">
        <QueryState q={all}>
          {(d) => d.items.length === 0
            ? <EmptyNote>No live classes scheduled yet.</EmptyNote>
            : (
              <div className="grid gap-4 lg:grid-cols-2">
                {d.items.map((live) => (
                  <LiveClassCard key={live.id} live={live} role="TEACHER" />))}
              </div>
            )}
        </QueryState>
      </SectionCard>
      <CoursePickerPage title="Schedule & Attendance"
        subtitle="Schedule classes and mark attendance per course">
        {(id) => <LiveManager courseId={id} />}
      </CoursePickerPage>
    </div>
  );
}

export function TeacherAssignments() {
  return (
    <CoursePickerPage title="Assignments"
      subtitle="Create assignments and evaluate submissions">
      {(id) => <AssignmentsManager courseId={id} />}
    </CoursePickerPage>
  );
}

export function TeacherQuizzes() {
  return (
    <CoursePickerPage title="Quizzes"
      subtitle="Create quizzes and grade short answers">
      {(id) => <QuizzesManager courseId={id} />}
    </CoursePickerPage>
  );
}
