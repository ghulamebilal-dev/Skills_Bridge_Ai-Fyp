"use client";
/** Phase 06 LMS shared components: progress ring, course cards, live-class
 * join gating (external provider link only — never fake in-app video),
 * discussions, announcements, completion checklist, dashboard sections.
 * Identity: navy/cyan/white Phase 1-5 system, Lucide icons, no emoji. */
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Award, BookOpen, CalendarClock, CheckCircle2, Clock, Download, Flag,
  GraduationCap, MessageSquare, PlayCircle, Radio, Send, Star, Trash2,
  Users, Video, XCircle, Zap,
} from "lucide-react";
import { pkr } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/phase02";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, ProgressBar, SectionCard,
  StatCard,
} from "@/components/role-shell";
import { Badge, Button, ErrorState, Input, Spinner, Textarea } from "@/components/ui";
import {
  del, downloadFile, fmtDuration, lms, post, pretty,
  type Announcement, type CompletionBreakdown, type Course,
  type LiveClass, type ProviderStatus, type Thread,
} from "@/lib/phase06";

/* ------------------------------------------------------------------ atoms */

export function Ring({ percent, size = 120, label }: {
  percent: number; size?: number; label?: string;
}) {
  const pct = Math.max(0, Math.min(100, percent || 0));
  const r = (size - 14) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}
      role="img" aria-label={`${label ?? "Progress"} ${Math.round(pct)} percent`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none"
          stroke="#e3f2ff" strokeWidth="10" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none"
          stroke="url(#sbRing)" strokeWidth="10" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c - (pct / 100) * c}
          className="transition-all motion-reduce:transition-none" />
        <defs>
          <linearGradient id="sbRing" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#00c2ff" />
            <stop offset="100%" stopColor="#0077ff" />
          </linearGradient>
        </defs>
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-2xl font-extrabold text-[#0F2A44]">
          {Math.round(pct)}%</span>
        {label && <span className="px-2 text-center text-[11px] font-medium text-[#5B7290]">{label}</span>}
      </div>
    </div>
  );
}

export function Notice({ tone = "info", children }: {
  tone?: "info" | "success" | "error" | "warn"; children: React.ReactNode;
}) {
  const cls = {
    info: "border-[#DCE8F7] bg-[#F5F9FF] text-[#0a2540]",
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    error: "border-red-200 bg-red-50 text-red-800",
    warn: "border-amber-200 bg-amber-50 text-amber-900",
  }[tone];
  return (
    <p role={tone === "error" ? "alert" : "status"}
      className={`rounded-xl border px-4 py-3 text-sm ${cls}`}>{children}</p>
  );
}

export function QueryState<T>({ q, children, empty }: {
  q: { isLoading: boolean; isError: boolean; error: unknown;
    data?: T; refetch: () => unknown };
  children: (data: T) => React.ReactNode;
  empty?: React.ReactNode;
}) {
  if (q.isLoading) return <Spinner label="Loading…" />;
  if (q.isError) {
    return <ErrorState message={(q.error as Error)?.message ?? "Failed to load"}
      onRetry={() => void q.refetch()} />;
  }
  if (q.data === undefined) return <>{empty ?? <EmptyNote>Nothing here yet.</EmptyNote>}</>;
  return <>{children(q.data)}</>;
}

export function StatusPill({ status }: { status: string }) {
  const good = ["published", "ACTIVE", "COMPLETED", "evaluated", "valid",
    "present", "live_window", "approved"];
  const bad = ["rejected", "suspended", "revoked", "cancelled", "absent",
    "CANCELLED"];
  const tone = good.includes(status) ? "mint"
    : bad.includes(status) ? "red" : "amber";
  return <Badge tone={tone}>{pretty(status)}</Badge>;
}

export function DemoBadge({ isDemo }: { isDemo?: boolean }) {
  return isDemo ? <Badge tone="grey">Demo</Badge> : null;
}

export function Rating({ rating }: {
  rating: { average: number; count: number } | null | undefined;
}) {
  if (!rating || rating.count === 0) return null;
  return (
    <span className="inline-flex items-center gap-1 text-sm">
      <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden />
      <strong>{rating.average.toFixed(1)}</strong>
      <span className="text-[#5B7290]">({rating.count})</span>
    </span>
  );
}

export const courseThumb = (c: Course) =>
  c.thumbnail_url
    ? (c.thumbnail_url.startsWith("http") ? c.thumbnail_url
      : `${(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1")
        .replace(/\/api\/v1\/?$/, "")}${c.thumbnail_url}`)
    : null;

export function CourseCard({ course, href, footer }: {
  course: Course; href: string; footer?: React.ReactNode;
}) {
  const thumb = courseThumb(course);
  return (
    <article className="sb-card sb-card-hover flex min-w-0 flex-col overflow-hidden">
      <Link href={href} className="block">
        {thumb ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={thumb} alt="" className="h-36 w-full object-cover" />
        ) : (
          <div className="sb-navy-bg flex h-36 items-center justify-center">
            <GraduationCap className="h-14 w-14 text-[#00c2ff] drop-shadow-[0_0_12px_rgba(0,194,255,0.8)]" aria-hidden />
          </div>
        )}
      </Link>
      <div className="flex min-w-0 flex-1 flex-col p-5">
        <p className="flex flex-wrap items-center gap-2">
          {course.category && <Badge>{course.category.name}</Badge>}
          {course.difficulty && <Badge tone="grey">{pretty(course.difficulty)}</Badge>}
          <DemoBadge isDemo={course.is_demo} />
        </p>
        <Link href={href}
          className="mt-2 line-clamp-2 font-bold text-[#0a2540] hover:text-[#0077e6]">
          {course.title}
        </Link>
        <p className="mt-1 line-clamp-2 text-sm text-[#47617f]">{course.description}</p>
        <p className="mt-2 truncate text-sm text-[#5B7290]">
          {course.teacher?.full_name} · {course.language}
        </p>
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-[#47617f]">
          <span className="inline-flex items-center gap-1">
            <BookOpen className="h-4 w-4 text-[#0077e6]" aria-hidden />
            {course.lessons_count} lessons</span>
          <span className="inline-flex items-center gap-1">
            <Clock className="h-4 w-4 text-[#0077e6]" aria-hidden />
            {fmtDuration(course.total_duration_minutes)}</span>
          <span className="inline-flex items-center gap-1">
            <Users className="h-4 w-4 text-[#0077e6]" aria-hidden />
            {course.enrolled_count}</span>
          <Rating rating={course.rating} />
        </p>
        {course.progress && (
          <div className="mt-3">
            <ProgressBar percent={course.progress.percent} label="Your progress" />
          </div>
        )}
        <div className="mt-4 flex items-center justify-between gap-2 border-t border-[#EFF6FF] pt-4">
          <strong className="text-[#0F2A44]">
            {course.is_free ? "Free" : pkr(course.price_pkr)}</strong>
          {footer}
        </div>
      </div>
    </article>
  );
}

/* ------------------------------------------------------------ live classes */

export function ProviderBanner() {
  const q = useQuery({
    queryKey: ["lms-provider-status"],
    queryFn: () => lms<ProviderStatus>("/live-classes/provider-status"),
    retry: 1,
  });
  const env = q.data?.env_api;
  if (!env || env.status === "ready") return null;
  return (
    <Notice tone="warn">
      Live classes open in the external meeting provider (Zoom, Google Meet
      or Teams) using the link your teacher scheduled. SkillBridge does not
      run in-app video for LMS classes
      {env.status ? ` — the built-in meeting provider is ${pretty(env.status)}` : ""}.
      Joining never marks attendance; your teacher records it.
    </Notice>
  );
}

export function LiveClassCard({ live, role }: {
  live: LiveClass; role: "STUDENT" | "TEACHER";
}) {
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const join = useMutation({
    mutationFn: () => post<LiveClass & { join_url: string;
      attendance_note?: string }>(`/live-classes/${live.id}/join`),
    onSuccess: (d) => {
      setErr(null);
      setMsg(d.attendance_note ??
        "Opening the external meeting. Attendance is marked by your teacher.");
      window.open(d.join_url, "_blank", "noopener,noreferrer");
    },
    onError: (e: Error) => { setMsg(null); setErr(e.message); },
  });
  const [now] = useState(() => Date.now());
  const opens = new Date(live.join_window_opens_at).getTime();
  const ends = new Date(live.ends_at).getTime();
  const gate = live.state === "cancelled" ? "Cancelled"
    : live.state === "ended" || now > ends ? "Ended"
    : now < opens ? `Join opens ${fmtDateTime(live.join_window_opens_at)}`
    : null;
  return (
    <article className="sb-card min-w-0 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2">
            <StatusPill status={live.state} />
            <DemoBadge isDemo={live.is_demo} />
            {live.state === "live_window" && (
              <span className="inline-flex items-center gap-1 text-xs font-bold text-red-700">
                <Radio className="h-4 w-4" aria-hidden /> Live window open
              </span>)}
          </p>
          <h3 className="mt-2 font-bold text-[#0a2540]">{live.title}</h3>
          {live.course_title && (
            <p className="text-sm text-[#5B7290]">{live.course_title}</p>)}
          {live.description && (
            <p className="mt-1 line-clamp-2 text-sm text-[#47617f]">{live.description}</p>)}
          <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-[#47617f]">
            <span className="inline-flex items-center gap-1.5">
              <CalendarClock className="h-4 w-4 text-[#0077e6]" aria-hidden />
              {fmtDateTime(live.starts_at)} ({live.timezone})</span>
            <span className="inline-flex items-center gap-1.5">
              <Clock className="h-4 w-4 text-[#0077e6]" aria-hidden />
              {live.duration_minutes} min</span>
            <span className="inline-flex items-center gap-1.5">
              <Video className="h-4 w-4 text-[#0077e6]" aria-hidden />
              External meeting link</span>
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-stretch gap-2">
          {role === "STUDENT" && (
            <Button disabled={!!gate || join.isPending}
              onClick={() => join.mutate()}>
              <Video className="h-4 w-4" aria-hidden />
              {join.isPending ? "Joining…" : gate ?? "Join class"}
            </Button>
          )}
          {role === "TEACHER" && live.host_url && live.state !== "cancelled" && (
            <a href={live.host_url} target="_blank" rel="noreferrer"
              className={primaryLinkCls}>
              <Video className="h-4 w-4" aria-hidden /> Host link
            </a>
          )}
          {live.recording_url && (
            <a href={live.recording_url} target="_blank" rel="noreferrer"
              className={outlineLinkCls}>
              <PlayCircle className="h-4 w-4" aria-hidden /> Recording
            </a>
          )}
        </div>
      </div>
      {msg && <div className="mt-3"><Notice tone="success">{msg}</Notice></div>}
      {err && <div className="mt-3"><Notice tone="error">{err}</Notice></div>}
    </article>
  );
}

/* ------------------------------------------------------- discussions etc. */

export function ReportButton({ targetType, targetId }: {
  targetType: string; targetId: string;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [done, setDone] = useState(false);
  const report = useMutation({
    mutationFn: () => post("/reports",
      { target_type: targetType, target_id: targetId, reason }),
    onSuccess: () => { setDone(true); setOpen(false); },
  });
  if (done) return <span className="text-xs font-medium text-[#5B7290]">Reported — thank you.</span>;
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1 text-xs font-semibold text-[#5B7290] hover:text-red-700">
        <Flag className="h-3.5 w-3.5" aria-hidden /> Report
      </button>
    );
  }
  return (
    <span className="flex w-full flex-wrap items-center gap-2">
      <Input value={reason} onChange={(e) => setReason(e.target.value)}
        placeholder="Why are you reporting this?" aria-label="Report reason"
        className="min-w-48 flex-1" />
      <Button variant="outline" disabled={reason.trim().length < 3 || report.isPending}
        onClick={() => report.mutate()}>Send report</Button>
      <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      {report.isError && (
        <span className="text-xs text-red-700">{(report.error as Error).message}</span>)}
    </span>
  );
}

function ThreadCard({ thread, courseId }: { thread: Thread; courseId: string }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [reply, setReply] = useState("");
  const detail = useQuery({
    queryKey: ["lms-thread", thread.id],
    queryFn: () => lms<Thread>(`/discussions/${thread.id}`),
    enabled: open, retry: 1,
  });
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["lms-thread", thread.id] });
    void qc.invalidateQueries({ queryKey: ["lms-discussions", courseId] });
  };
  const addReply = useMutation({
    mutationFn: () => post(`/discussions/${thread.id}/replies`, { body: reply }),
    onSuccess: () => { setReply(""); invalidate(); },
  });
  const remove = useMutation({
    mutationFn: (path: string) => del(path),
    onSuccess: invalidate,
  });
  const replies = detail.data?.replies ?? thread.replies ?? [];
  return (
    <article className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h4 className="font-bold text-[#0a2540]">{thread.title}</h4>
          <p className="text-xs text-[#5B7290]">
            {thread.author_name ?? "Member"} · {fmtDateTime(thread.created_at)}
            {thread.is_hidden && " · hidden by moderator"}
          </p>
        </div>
        <span className="flex items-center gap-3">
          <ReportButton targetType="discussion_thread" targetId={thread.id} />
          <button type="button" aria-label="Delete thread"
            onClick={() => remove.mutate(`/discussions/${thread.id}`)}
            className="text-[#5B7290] hover:text-red-700">
            <Trash2 className="h-4 w-4" aria-hidden />
          </button>
        </span>
      </div>
      <p className="mt-2 whitespace-pre-wrap text-sm text-[#0a2540]">{thread.body}</p>
      <button type="button" onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
        <MessageSquare className="h-4 w-4" aria-hidden />
        {open ? "Hide replies" : `Replies (${thread.replies_count})`}
      </button>
      {open && (
        <div className="mt-3 space-y-3">
          {detail.isLoading && <Spinner label="Loading replies…" />}
          {detail.isError && (
            <Notice tone="error">{(detail.error as Error).message}</Notice>)}
          {replies.map((r) => (
            <div key={r.id} className="rounded-xl bg-white p-3">
              <p className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#5B7290]">
                <span>{r.author_name ?? "Member"} · {fmtDateTime(r.created_at)}
                  {r.is_hidden && " · hidden"}</span>
                <span className="flex items-center gap-3">
                  <ReportButton targetType="discussion_reply" targetId={r.id} />
                  <button type="button" aria-label="Delete reply"
                    onClick={() => remove.mutate(`/discussion-replies/${r.id}`)}
                    className="hover:text-red-700">
                    <Trash2 className="h-3.5 w-3.5" aria-hidden />
                  </button>
                </span>
              </p>
              <p className="mt-1 whitespace-pre-wrap text-sm">{r.body}</p>
            </div>
          ))}
          {detail.data && replies.length === 0 && (
            <EmptyNote>No replies yet. Start the conversation.</EmptyNote>)}
          <div className="flex flex-wrap gap-2">
            <Input value={reply} onChange={(e) => setReply(e.target.value)}
              placeholder="Write a reply…" aria-label="Write a reply"
              className="min-w-48 flex-1 bg-white" />
            <Button disabled={!reply.trim() || addReply.isPending}
              onClick={() => addReply.mutate()}>
              <Send className="h-4 w-4" aria-hidden /> Reply
            </Button>
          </div>
          {addReply.isError && (
            <Notice tone="error">{(addReply.error as Error).message}</Notice>)}
        </div>
      )}
    </article>
  );
}

export function DiscussionPanel({ courseId, lessonId }: {
  courseId: string; lessonId?: string;
}) {
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const q = useQuery({
    queryKey: ["lms-discussions", courseId, lessonId ?? ""],
    queryFn: () => lms<{ items: Thread[]; total: number }>(
      `/courses/${courseId}/discussions${lessonId ? `?lesson_id=${lessonId}` : ""}`),
    retry: 1,
  });
  const create = useMutation({
    mutationFn: () => post(`/courses/${courseId}/discussions`,
      { title, body, ...(lessonId ? { lesson_id: lessonId } : {}) }),
    onSuccess: () => {
      setTitle(""); setBody("");
      void qc.invalidateQueries({ queryKey: ["lms-discussions", courseId] });
    },
  });
  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-[#DCE8F7] bg-white p-4">
        <h4 className="font-bold text-[#0a2540]">Start a discussion</h4>
        <div className="mt-3 space-y-2">
          <Input value={title} onChange={(e) => setTitle(e.target.value)}
            placeholder="Discussion title" aria-label="Discussion title" />
          <Textarea value={body} onChange={(e) => setBody(e.target.value)}
            placeholder="Ask a question or share an idea…"
            aria-label="Discussion body" rows={3} />
          <Button disabled={title.trim().length < 3 || !body.trim() || create.isPending}
            onClick={() => create.mutate()}>
            <Send className="h-4 w-4" aria-hidden /> Post discussion
          </Button>
          {create.isError && (
            <Notice tone="error">{(create.error as Error).message}</Notice>)}
        </div>
      </div>
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No discussions yet in this course.</EmptyNote>
          : (
            <div className="space-y-3">
              {d.items.map((t) => (
                <ThreadCard key={t.id} thread={t} courseId={courseId} />))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

export function AnnouncementsList({ courseId }: { courseId: string }) {
  const q = useQuery({
    queryKey: ["lms-announcements", courseId],
    queryFn: () => lms<{ items: Announcement[] }>(
      `/courses/${courseId}/announcements`),
    retry: 1,
  });
  return (
    <QueryState q={q}>
      {(d) => d.items.length === 0
        ? <EmptyNote>No announcements yet.</EmptyNote>
        : (
          <div className="space-y-3">
            {d.items.map((a) => (
              <article key={a.id}
                className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-4">
                <h4 className="font-bold text-[#0a2540]">{a.title}</h4>
                <p className="text-xs text-[#5B7290]">{fmtDateTime(a.created_at)}</p>
                <p className="mt-1 whitespace-pre-wrap text-sm">{a.body}</p>
                <p className="mt-2">
                  <ReportButton targetType="course_announcement" targetId={a.id} />
                </p>
              </article>
            ))}
          </div>
        )}
    </QueryState>
  );
}

export function CompletionChecklist({ data }: { data: CompletionBreakdown }) {
  const rows: { label: string; detail: string; met: boolean }[] = [
    { label: "Lessons",
      detail: `${data.lessons.completed_lessons}/${data.lessons.total_lessons} completed (${Math.round(data.lessons.percent)}%, need ${data.lessons.required_percent}%)`,
      met: data.lessons.met },
    { label: "Assignments",
      detail: data.assignments.required
        ? `${data.assignments.evaluated}/${data.assignments.published} evaluated`
        : "Not required for completion",
      met: data.assignments.met },
    { label: "Quizzes",
      detail: data.quizzes.required
        ? `${data.quizzes.passed}/${data.quizzes.published} passed`
        : "Not required for completion",
      met: data.quizzes.met },
    { label: "Attendance",
      detail: data.attendance.required_percent != null
        ? `${data.attendance.percent ?? "—"}% attended (need ${data.attendance.required_percent}%)`
        : "Not required for completion",
      met: data.attendance.met },
  ];
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.label}
          className="flex items-start gap-3 rounded-xl bg-[#F5F9FF] px-4 py-3">
          {r.met
            ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" aria-hidden />
            : <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden />}
          <span className="min-w-0">
            <strong className="text-sm text-[#0a2540]">{r.label}</strong>
            <span className="block text-sm text-[#47617f]">{r.detail}</span>
          </span>
        </li>
      ))}
      {data.complete && (
        <li className="flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-900">
          <Award className="h-5 w-5" aria-hidden /> Course complete — certificate issued.
        </li>
      )}
    </ul>
  );
}

export function MaterialRow({ material }: {
  material: { id: string; title: string; original_filename: string;
    size_bytes: number; material_kind: string; is_demo: boolean;
    download_url: string };
}) {
  const [err, setErr] = useState<string | null>(null);
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F5F9FF] px-4 py-3">
      <span className="min-w-0">
        <span className="flex flex-wrap items-center gap-2 font-medium text-[#0a2540]">
          {material.title} <DemoBadge isDemo={material.is_demo} />
        </span>
        <span className="block truncate text-xs text-[#5B7290]">
          {material.original_filename} · {pretty(material.material_kind)} ·{" "}
          {(material.size_bytes / 1024).toFixed(1)} KB
        </span>
        {err && <span className="block text-xs text-red-700">{err}</span>}
      </span>
      <Button variant="outline"
        onClick={() => downloadFile(material.download_url,
          material.original_filename).catch((e: Error) => setErr(e.message))}>
        <Download className="h-4 w-4" aria-hidden /> Download
      </Button>
    </li>
  );
}

/* ------------------------------------------------------ dashboard sections */

export function StudentLmsSection() {
  const q = useQuery({
    queryKey: ["lms-student-dashboard"],
    queryFn: () => lms<import("@/lib/phase06").StudentDashboard>(
      "/dashboard/student"),
    retry: 1,
  });
  if (q.isLoading) {
    return (
      <SectionCard title="My Learning (LMS)">
        <Spinner label="Loading your courses…" />
      </SectionCard>
    );
  }
  if (q.isError || !q.data) {
    return (
      <SectionCard title="My Learning (LMS)">
        <ErrorState message={(q.error as Error)?.message ?? "Unavailable"}
          onRetry={() => void q.refetch()} />
      </SectionCard>
    );
  }
  const d = q.data;
  const next = d.continue_learning[0];
  return (
    <SectionCard title="My Learning (LMS)"
      subtitle="Courses, live classes, assignments and certificates"
      action={<Link href="/student/lms"
        className="text-sm font-semibold text-[#0077e6] hover:underline">
        Open Learning Home</Link>}>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Enrolled courses" icon={BookOpen}
          href="/student/lms/my-courses" value={String(d.enrolled_courses)}
          sub={`${d.in_progress_courses} in progress`} />
        <StatCard label="Completed" icon={Award}
          href="/student/lms/certificates" value={String(d.completed_courses)}
          sub={`${d.certificates} certificates`} tone="green" />
        <StatCard label="Learning hours" icon={Clock}
          href="/student/lms/progress"
          value={String(d.learning_time.total_hours)}
          sub="Study sessions + completed lessons" />
        <StatCard label="Total XP" icon={Zap} href="/student/achievements"
          value={d.total_xp.toLocaleString()} sub="From the XP ledger"
          tone="amber" />
      </div>
      {next ? (
        <div className="mt-4 flex flex-wrap items-center gap-4 rounded-2xl bg-[#F5F9FF] p-4">
          <Ring percent={next.progress.percent} size={84} label="complete" />
          <div className="min-w-0 flex-1">
            <p className="text-xs font-bold uppercase tracking-wide text-[#0077e6]">
              Continue learning</p>
            <p className="truncate font-bold text-[#0a2540]">{next.course.title}</p>
            <p className="text-sm text-[#47617f]">
              {next.progress.completed_lessons}/{next.progress.total_lessons} lessons
              {d.pending_assignments.length > 0 &&
                ` · ${d.pending_assignments.length} assignment(s) pending`}
              {d.upcoming_live_classes.length > 0 &&
                ` · next live class ${fmtDate(d.upcoming_live_classes[0].starts_at)}`}
            </p>
          </div>
          <Link href={`/student/lms/courses/${next.course.id}/learn`}
            className={primaryLinkCls}>
            <PlayCircle className="h-4 w-4" aria-hidden /> Continue
          </Link>
        </div>
      ) : (
        <div className="mt-4">
          <EmptyNote>
            No enrolled courses yet.{" "}
            <Link href="/student/lms/catalog"
              className="font-semibold text-[#0077e6] hover:underline">
              Explore the course catalog</Link>.
          </EmptyNote>
        </div>
      )}
    </SectionCard>
  );
}

export function TeacherLmsSection() {
  const q = useQuery({
    queryKey: ["lms-teacher-dashboard"],
    queryFn: () => lms<import("@/lib/phase06").TeacherDashboard>(
      "/dashboard/teacher"),
    retry: 1,
  });
  if (q.isLoading) {
    return (
      <SectionCard title="LMS Teaching">
        <Spinner label="Loading LMS stats…" />
      </SectionCard>
    );
  }
  if (q.isError || !q.data) {
    return (
      <SectionCard title="LMS Teaching">
        <ErrorState message={(q.error as Error)?.message ?? "Unavailable"}
          onRetry={() => void q.refetch()} />
      </SectionCard>
    );
  }
  const d = q.data;
  return (
    <SectionCard title="LMS Teaching"
      subtitle="Course publishing, grading queues and live classes"
      action={<Link href="/expert/lms"
        className="text-sm font-semibold text-[#0077e6] hover:underline">
        Manage courses</Link>}>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Published courses" icon={BookOpen} href="/expert/lms"
          value={String(d.published_courses)}
          sub={`${d.total_courses} total`} />
        <StatCard label="Enrolled students" icon={Users} href="/expert/students"
          value={String(d.enrolled_students)} sub="Unique across courses" />
        <StatCard label="Assignments to evaluate" icon={Clock}
          href="/expert/lms/assignments"
          value={String(d.pending_assignment_evaluations)}
          sub="Submitted / under review" tone="amber" />
        <StatCard label="Quiz grading queue" icon={CheckCircle2}
          href="/expert/lms/quizzes" value={String(d.pending_quiz_grading)}
          sub="Short answers awaiting marks" tone="amber" />
      </div>
      {d.upcoming_live_classes.length > 0 && (
        <p className="mt-4 text-sm text-[#47617f]">
          Next live class: <strong>{d.upcoming_live_classes[0].title}</strong>{" "}
          · {fmtDateTime(d.upcoming_live_classes[0].starts_at)} ·{" "}
          <Link href="/expert/lms/live-classes"
            className="font-semibold text-[#0077e6] hover:underline">
            View live classes</Link>
        </p>
      )}
    </SectionCard>
  );
}
