"use client";
/** Phase 06 student LMS screens, wired to /api/v1/lms. Real DB data only;
 * demo rows are labelled, ratings render only when the API returns one. */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Award, BookOpen, Bot, CalendarCheck, CheckCircle2, ChevronLeft, ChevronRight,
  ClipboardCheck, Clock, Compass, Download, ExternalLink, FileText,
  GraduationCap, Lock, PlayCircle, Save, Search, ShieldCheck, Timer,
  Trophy, Zap,
} from "lucide-react";
import { api, pkr } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/phase02";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, ProgressBar, SectionCard,
  StatCard,
} from "@/components/role-shell";
import { Badge, Button, Field, Input, Select, Spinner, Textarea } from "@/components/ui";
import {
  AnnouncementsList, CompletionChecklist, CourseCard, DemoBadge,
  DiscussionPanel, LiveClassCard, MaterialRow, Notice, ProviderBanner,
  QueryState, Rating, Ring, StatusPill,
} from "@/components/phase06";
import {
  downloadFile, fetchObjectUrl, fmtDuration, lms, post, pretty, put,
  xpMessage, type Assignment, type Category, type Certificate,
  type Course, type Lesson, type LiveClass, type Quiz, type QuizAttempt,
  type StudentDashboard,
} from "@/lib/phase06";

const courseHref = (id: string) => `/student/lms/courses/${id}`;
const learnHref = (id: string, lessonId?: string | null) =>
  `/student/lms/courses/${id}/learn${lessonId ? `?lesson=${lessonId}` : ""}`;

/* ---------------------------------------------------------------- home */

export function LmsHome() {
  const q = useQuery({
    queryKey: ["lms-student-dashboard"],
    queryFn: () => lms<StudentDashboard>("/dashboard/student"), retry: 1,
  });
  const mine = useQuery({
    queryKey: ["lms-my-learning"],
    queryFn: () => lms<{ items: Course[] }>("/my-learning"), retry: 1,
  });
  return (
    <QueryState q={q}>
      {(d) => {
        const hero = d.continue_learning[0];
        return (
          <div className="space-y-6">
            <section className="sb-navy-bg overflow-hidden rounded-3xl p-6 text-white shadow-[0_18px_40px_rgba(2,11,46,0.35)] sm:p-8">
              <div className="flex flex-wrap items-center gap-6">
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-bold uppercase tracking-widest text-[#00c2ff]">
                    Continue learning</p>
                  {hero ? (
                    <>
                      <h2 className="mt-2 text-2xl font-extrabold sm:text-3xl">
                        {hero.course.title}</h2>
                      <p className="mt-2 max-w-xl text-sm text-blue-100/90">
                        {hero.progress.completed_lessons} of{" "}
                        {hero.progress.total_lessons} lessons complete
                        {hero.last_accessed_at &&
                          ` · last opened ${fmtDate(hero.last_accessed_at)}`}
                      </p>
                      <div className="mt-5 flex flex-wrap gap-3">
                        <Link href={learnHref(hero.course.id, hero.last_lesson_id)}
                          className={primaryLinkCls}>
                          <PlayCircle className="h-4 w-4" aria-hidden /> Resume course
                        </Link>
                        <Link href="/student/lms/catalog"
                          className="inline-flex items-center justify-center gap-2 rounded-full border-[1.5px] border-cyan-300/60 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/10">
                          <Compass className="h-4 w-4" aria-hidden /> Explore courses
                        </Link>
                      </div>
                    </>
                  ) : (
                    <>
                      <h2 className="mt-2 text-2xl font-extrabold sm:text-3xl">
                        {d.enrolled_courses > 0
                          ? "All caught up — nice work"
                          : "Start your first course"}</h2>
                      <p className="mt-2 max-w-xl text-sm text-blue-100/90">
                        {d.enrolled_courses > 0
                          ? `You have completed ${d.completed_courses} course(s) and earned ${d.certificates} certificate(s). Explore the catalog for your next course.`
                          : "Browse the catalog, enrol in a free or paid course, and track lessons, assignments, quizzes and certificates here."}
                      </p>
                      <Link href="/student/lms/catalog"
                        className={`${primaryLinkCls} mt-5`}>
                        <Compass className="h-4 w-4" aria-hidden /> Explore courses
                      </Link>
                    </>
                  )}
                </div>
                <div className="rounded-3xl bg-white/95 p-4">
                  <Ring percent={d.overall_progress_percent} size={128}
                    label="overall progress" />
                </div>
              </div>
            </section>

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard label="Enrolled courses" icon={BookOpen}
                href="/student/lms/my-courses"
                value={String(d.enrolled_courses)}
                sub={`${d.in_progress_courses} in progress${d.pending_payment_courses ? ` · ${d.pending_payment_courses} pending payment` : ""}`} />
              <StatCard label="Completed courses" icon={GraduationCap}
                href="/student/lms/my-courses"
                value={String(d.completed_courses)}
                sub={`${d.certificates} certificate(s) earned`} tone="green" />
              <StatCard label="Learning hours" icon={Clock}
                href="/student/lms/progress"
                value={String(d.learning_time.total_hours)}
                sub="Study sessions + lesson time" />
              <StatCard label="Total XP" icon={Zap} href="/student/achievements"
                value={d.total_xp.toLocaleString()}
                sub="From verified activity" tone="amber" />
            </div>

            <SectionCard title="My Courses"
              subtitle="Pick up where you left off"
              action={<Link href="/student/lms/my-courses"
                className="text-sm font-semibold text-[#0077e6] hover:underline">
                View all</Link>}>
              <QueryState q={mine}>
                {(m) => {
                  const active = m.items.filter((c) =>
                    c.enrollment?.status !== "PENDING_PAYMENT");
                  return active.length === 0
                    ? <EmptyNote>No enrolled courses yet.</EmptyNote>
                    : (
                      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                        {active.slice(0, 6).map((c) => (
                          <CourseCard key={c.id} course={c} href={courseHref(c.id)}
                            footer={(
                              <Link href={learnHref(c.id, c.enrollment?.last_lesson_id)}
                                className={primaryLinkCls}>Continue</Link>
                            )} />
                        ))}
                      </div>
                    );
                }}
              </QueryState>
            </SectionCard>

            <div className="grid items-start gap-6 lg:grid-cols-2">
              <SectionCard title="Upcoming Live Classes"
                action={<Link href="/student/lms/live-classes"
                  className="text-sm font-semibold text-[#0077e6] hover:underline">
                  View all</Link>}>
                {d.upcoming_live_classes.length === 0
                  ? <EmptyNote>No upcoming live classes in your courses.</EmptyNote>
                  : (
                    <div className="space-y-3">
                      {d.upcoming_live_classes.slice(0, 3).map((live) => (
                        <LiveClassCard key={live.id} live={live} role="STUDENT" />
                      ))}
                    </div>
                  )}
              </SectionCard>
              <div className="space-y-6">
                <SectionCard title="Pending Assignments"
                  action={<Link href="/student/lms/assignments"
                    className="text-sm font-semibold text-[#0077e6] hover:underline">
                    View all</Link>}>
                  {d.pending_assignments.length === 0
                    ? <EmptyNote>Nothing pending. Nice work.</EmptyNote>
                    : (
                      <ul className="space-y-2">
                        {d.pending_assignments.slice(0, 5).map((a) => (
                          <li key={a.id}>
                            <Link href={`/student/lms/assignments/${a.id}`}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F5F9FF] px-4 py-3 transition hover:bg-[#EFF6FF]">
                              <span className="min-w-0">
                                <span className="block truncate font-semibold text-[#0a2540]">
                                  {a.title}</span>
                                <span className="block truncate text-xs text-[#5B7290]">
                                  {a.course_title} · due {fmtDateTime(a.deadline)}</span>
                              </span>
                              <StatusPill status={a.my_status ?? "pending"} />
                            </Link>
                          </li>
                        ))}
                      </ul>
                    )}
                </SectionCard>
                <SectionCard title="Recent Quiz Results"
                  action={<Link href="/student/lms/quizzes"
                    className="text-sm font-semibold text-[#0077e6] hover:underline">
                    View quizzes</Link>}>
                  {d.recent_quiz_results.length === 0
                    ? <EmptyNote>No quiz attempts yet.</EmptyNote>
                    : (
                      <ul className="space-y-2">
                        {d.recent_quiz_results.slice(0, 5).map((r) => (
                          <li key={r.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F5F9FF] px-4 py-3">
                            <span className="min-w-0">
                              <span className="block truncate font-semibold text-[#0a2540]">
                                {r.quiz_title}</span>
                              <span className="block text-xs text-[#5B7290]">
                                {fmtDate(r.submitted_at)}</span>
                            </span>
                            <span className="text-sm font-bold text-[#0077e6]">
                              {r.percent != null ? `${Math.round(r.percent)}%` : pretty(r.grading_status)}
                              {r.passed != null && (r.passed ? " · Passed" : " · Not passed")}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                </SectionCard>
                <SectionCard title="Attendance Overview"
                  action={<Link href="/student/lms/progress"
                    className="text-sm font-semibold text-[#0077e6] hover:underline">
                    Details</Link>}>
                  <div className="flex items-center gap-5">
                    <Ring percent={d.attendance.percent ?? 0} size={96}
                      label="attendance" />
                    <p className="text-sm text-[#47617f]">
                      {d.attendance.marked === 0
                        ? "No attendance marked yet. Your teacher marks attendance for live classes."
                        : `${d.attendance.attended} attended of ${d.attendance.marked} marked session(s).`}
                    </p>
                  </div>
                </SectionCard>
              </div>
            </div>
          </div>
        );
      }}
    </QueryState>
  );
}

/* ------------------------------------------------------------ my courses */

export function MyCourses() {
  const q = useQuery({
    queryKey: ["lms-my-learning"],
    queryFn: () => lms<{ items: Course[] }>("/my-learning"), retry: 1,
  });
  return (
    <SectionCard title="My Courses"
      subtitle="Every course you are enrolled in, with your real progress"
      action={<Link href="/student/lms/catalog" className={primaryLinkCls}>
        <Compass className="h-4 w-4" aria-hidden /> Explore courses</Link>}>
      <QueryState q={q}>
        {(d) => d.items.length === 0 ? (
          <EmptyNote>
            You are not enrolled in any course yet.{" "}
            <Link href="/student/lms/catalog"
              className="font-semibold text-[#0077e6] hover:underline">
              Browse the catalog</Link> to get started.
          </EmptyNote>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {d.items.map((c) => (
              <CourseCard key={c.id} course={c} href={courseHref(c.id)}
                footer={c.enrollment?.status === "PENDING_PAYMENT" ? (
                  <span className="flex flex-col items-end gap-1">
                    <StatusPill status="PENDING_PAYMENT" />
                    <Link href={courseHref(c.id)}
                      className="text-sm font-semibold text-[#0077e6] hover:underline">
                      Complete sandbox checkout</Link>
                  </span>
                ) : (
                  <Link href={learnHref(c.id, c.enrollment?.last_lesson_id)}
                    className={primaryLinkCls}>
                    {c.enrollment?.status === "COMPLETED" ? "Review" : "Continue"}
                  </Link>
                )} />
            ))}
          </div>
        )}
      </QueryState>
    </SectionCard>
  );
}

/* --------------------------------------------------------------- catalog */

export function Catalog() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [price, setPrice] = useState("");
  const [language, setLanguage] = useState("");
  const [sort, setSort] = useState("newest");
  const cats = useQuery({
    queryKey: ["lms-categories"],
    queryFn: () => lms<{ items: Category[] }>("/categories"), retry: 1,
  });
  const params = new URLSearchParams();
  if (search.trim()) params.set("q", search.trim());
  if (category) params.set("category_id", category);
  if (difficulty) params.set("difficulty", difficulty);
  if (price) params.set("price", price);
  if (language.trim()) params.set("language", language.trim());
  params.set("sort", sort);
  const q = useQuery({
    queryKey: ["lms-explore", params.toString()],
    queryFn: () => lms<{ items: Course[]; total: number }>(
      `/explore?${params.toString()}`),
    retry: 1,
  });
  return (
    <div className="space-y-6">
      <SectionCard title="Explore Courses"
        subtitle="Published courses from verified teachers">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5B7290]" aria-hidden />
            <Input value={search} onChange={(e) => setSearch(e.target.value)}
              placeholder="Search courses…" aria-label="Search courses"
              className="pl-10" />
          </div>
          <Select value={category} aria-label="Category"
            onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {(cats.data?.items ?? []).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>))}
          </Select>
          <Select value={difficulty} aria-label="Difficulty"
            onChange={(e) => setDifficulty(e.target.value)}>
            <option value="">All levels</option>
            <option value="beginner">Beginner</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
            <option value="all_levels">All levels (course)</option>
          </Select>
          <Select value={price} aria-label="Price"
            onChange={(e) => setPrice(e.target.value)}>
            <option value="">Free &amp; paid</option>
            <option value="free">Free</option>
            <option value="paid">Paid</option>
          </Select>
          <Select value={sort} aria-label="Sort"
            onChange={(e) => setSort(e.target.value)}>
            <option value="newest">Newest first</option>
            <option value="price_asc">Price: low to high</option>
            <option value="price_desc">Price: high to low</option>
            <option value="rating">Highest rated</option>
          </Select>
          <Input value={language} onChange={(e) => setLanguage(e.target.value)}
            placeholder="Language (e.g. English)" aria-label="Language" />
        </div>
      </SectionCard>
      <QueryState q={q}>
        {(d) => d.items.length === 0 ? (
          <EmptyNote>No published courses match those filters yet.</EmptyNote>
        ) : (
          <>
            <p className="text-sm text-[#47617f]">{d.total} course(s) found</p>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {d.items.map((c) => (
                <CourseCard key={c.id} course={c} href={courseHref(c.id)}
                  footer={c.enrolled ? (
                    <Link href={learnHref(c.id)} className={primaryLinkCls}>
                      Continue</Link>
                  ) : (
                    <Link href={courseHref(c.id)} className={primaryLinkCls}>
                      View course</Link>
                  )} />
              ))}
            </div>
          </>
        )}
      </QueryState>
    </div>
  );
}

/* ---------------------------------------------------------- course detail */

interface PaymentConfig {
  sandbox_enabled: boolean;
  provider: string;
  provider_configured: boolean;
  mode: string;
}

export function CourseDetail({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const router = useRouter();
  const searchParams = useSearchParams();
  const payment = searchParams.get("payment");
  const paymentReturn = payment === "return";
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const payConfig = useQuery({
    queryKey: ["payments-config"],
    queryFn: () => api<PaymentConfig>("/payments/config"),
    staleTime: 30_000,
  });
  const q = useQuery({
    queryKey: ["lms-course", courseId],
    queryFn: () => lms<Course>(`/courses/${courseId}`), retry: 1,
    refetchInterval: (query) => paymentReturn && !query.state.data?.enrolled
      ? 2000 : false,
  });
  // Derived from the URL + server state (no effect-driven setState): the
  // return URL alone never unlocks anything; only enrollment state confirms.
  const paymentNotice = payment === "cancelled"
    ? "Checkout was cancelled. No payment was confirmed."
    : paymentReturn
      ? (q.data?.enrolled
          ? "Provider-confirmed payment received. Course access is active."
          : "Returned from checkout. Waiting for server payment confirmation…")
      : null;
  const notice = msg ?? paymentNotice;
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["lms-course", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-my-learning"] });
    void qc.invalidateQueries({ queryKey: ["lms-student-dashboard"] });
    void qc.invalidateQueries({ queryKey: ["lms-explore"] });
  };
  const enrol = useMutation({
    mutationFn: async (): Promise<string | null> => {
      const res = await post<{
        status: string;
        warnings?: { missing_prerequisites?: { title: string }[] }[];
        payment: { required: boolean; sandbox_label?: string };
      }>(`/courses/${courseId}/enroll`);
      const warn = res.warnings?.[0]?.missing_prerequisites?.length
        ? ` Note: prerequisite course(s) not completed yet: ${res.warnings[0].missing_prerequisites.map((m) => m.title).join(", ")}.`
        : "";
      if (!res.payment.required) return `Enrolled successfully.${warn}`;
      const cfg = await api<PaymentConfig>("/payments/config");
      if (cfg.sandbox_enabled) {
        // Legacy sandbox checkout, explicitly labelled SANDBOX (no real money).
        const txn = await api<{ id: string; sandbox_label?: string }>(
          "/payments/checkout",
          { method: "POST", body: JSON.stringify({ course_service_id: courseId }) });
        await api(`/payments/${txn.id}/sandbox-pay`,
          { method: "POST", body: JSON.stringify({ outcome: "success" }) });
        return `SANDBOX checkout complete — no real payment was taken. You are enrolled.${warn}`;
      }
      if (!cfg.provider_configured || cfg.provider === "sandbox") {
        throw new Error("Payment provider is not configured. No payment was attempted.");
      }
      const origin = window.location.origin;
      const session = await api<{
        id: string; checkout_url?: string | null; status?: string;
      }>("/payments/checkout/session", {
        method: "POST",
        body: JSON.stringify({
          provider: cfg.provider,
          course_service_id: courseId,
          success_url: `${origin}/student/lms/courses/${courseId}?payment=return`,
          cancel_url: `${origin}/student/lms/courses/${courseId}?payment=cancelled`,
        }),
      });
      if (!session.checkout_url) {
        return `Enrolled successfully.${warn}`;
      }
      // Hosted provider page (Stripe / wallet). Confirmation arrives only via
      // signed server webhook/callback before course content unlocks.
      window.location.assign(session.checkout_url);
      return null;
    },
    onSuccess: (m) => {
      if (m) { setErr(null); setMsg(m); }
      invalidate();
    },
    onError: (e: Error) => { setMsg(null); setErr(e.message); invalidate(); },
  });
  const pay = payConfig.data;
  const canPayNow = !!pay && (pay.sandbox_enabled ||
    (pay.provider_configured && pay.provider !== "sandbox"));
  const paymentHint = !pay ? ""
    : pay.sandbox_enabled
      ? "SANDBOX — simulated payment, no real charge."
      : pay.provider_configured && pay.provider !== "sandbox"
        ? `Secure hosted checkout via ${pay.provider} (${pay.mode} mode).`
        : "Payment provider is not configured.";
  return (
    <QueryState q={q}>
      {(c) => (
        <div className="space-y-6">
          <section className="sb-navy-bg overflow-hidden rounded-3xl p-6 text-white shadow-[0_18px_40px_rgba(2,11,46,0.35)] sm:p-8">
            <p className="flex flex-wrap items-center gap-2">
              {c.category && <Badge>{c.category.name}</Badge>}
              {c.difficulty && <Badge tone="grey">{pretty(c.difficulty)}</Badge>}
              <DemoBadge isDemo={c.is_demo} />
              <Rating rating={c.rating} />
            </p>
            <h2 className="mt-3 text-2xl font-extrabold sm:text-3xl">{c.title}</h2>
            <p className="mt-2 max-w-3xl text-sm text-blue-100/90">{c.description}</p>
            <p className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-sm text-blue-100">
              <span>Teacher: <strong className="text-white">{c.teacher?.full_name}</strong>
                {c.teacher?.headline ? ` · ${c.teacher.headline}` : ""}</span>
              <span>{c.lessons_count} lessons · {c.modules_count} modules</span>
              <span>{fmtDuration(c.total_duration_minutes)} · {c.language}</span>
              <span>{c.enrolled_count} enrolled</span>
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              {c.enrolled ? (
                <>
                  <Link href={learnHref(c.id)} className={primaryLinkCls}>
                    <PlayCircle className="h-4 w-4" aria-hidden />
                    {c.enrollment_status === "COMPLETED"
                      ? "Review course" : "Continue learning"}
                  </Link>
                  <span className="text-sm text-blue-100">
                    Enrolled{c.progress
                      ? ` · ${Math.round(c.progress.percent)}% complete` : ""}
                  </span>
                </>
              ) : c.enrollment_status === "PENDING_PAYMENT" ? (
                <>
                  <Button disabled={enrol.isPending || (!c.is_free && !canPayNow)}
                    onClick={() => enrol.mutate()}>
                    {enrol.isPending ? "Processing…"
                      : c.is_free ? "Complete enrolment"
                      : pay?.sandbox_enabled
                        ? `Complete SANDBOX checkout (${pkr(c.price_pkr)})`
                        : pay?.provider_configured && pay.provider !== "sandbox"
                          ? `Continue to ${pay.provider} checkout (${pkr(c.price_pkr)})`
                          : "Payment unavailable"}
                  </Button>
                  <span className="text-sm text-blue-100">
                    {paymentHint || "Loading payment options…"}</span>
                </>
              ) : (
                <>
                  <Button disabled={enrol.isPending || (!c.is_free && !canPayNow)}
                    onClick={() => enrol.mutate()}>
                    {enrol.isPending ? "Starting checkout…"
                      : c.is_free ? "Enrol free"
                      : `Enrol — ${pkr(c.price_pkr)}`}
                  </Button>
                  {!c.is_free && paymentHint && (
                    <span className="text-sm text-blue-100">{paymentHint}</span>)}
                </>
              )}
              <button type="button" onClick={() => router.push("/student/lms/catalog")}
                className="text-sm font-semibold text-cyan-200 hover:underline">
                Back to catalog
              </button>
            </div>
            {notice && <div className="mt-4"><Notice tone="success">{notice}</Notice></div>}
            {err && <div className="mt-4"><Notice tone="error">{err}</Notice></div>}
            {!!c.missing_prerequisites?.length && !c.enrolled && (
              <div className="mt-4">
                <Notice tone="warn">
                  Prerequisite course(s) not completed:{" "}
                  {c.missing_prerequisites.map((m) => m.title).join(", ")}
                  {c.prerequisite_mode === "block"
                    ? " — enrolment is blocked until they are complete."
                    : " — you can still enrol (warning mode)."}
                </Notice>
              </div>
            )}
          </section>

          <div className="grid items-start gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <SectionCard title="Curriculum"
                subtitle={c.enrolled
                  ? "Open the player to watch, read and complete lessons"
                  : "Preview lessons are open; enrol to access everything"}>
                {(c.modules ?? []).length === 0
                  ? <EmptyNote>No modules published yet.</EmptyNote>
                  : (
                    <div className="space-y-4">
                      {(c.modules ?? []).map((m, mi) => (
                        <div key={m.id}>
                          <h3 className="font-bold text-[#0a2540]">
                            Module {mi + 1}: {m.title}</h3>
                          {m.description && (
                            <p className="text-sm text-[#47617f]">{m.description}</p>)}
                          <ul className="mt-2 space-y-1.5">
                            {m.lessons.map((l) => (
                              <li key={l.id}
                                className="flex flex-wrap items-center gap-2 rounded-xl bg-[#F5F9FF] px-4 py-2.5 text-sm">
                                {l.completed
                                  ? <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
                                  : l.accessible
                                    ? <PlayCircle className="h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                                    : <Lock className="h-4 w-4 shrink-0 text-[#5B7290]" aria-hidden />}
                                <span className="min-w-0 flex-1 truncate font-medium text-[#0a2540]">
                                  {l.title}</span>
                                <Badge tone="grey">{pretty(l.lesson_type)}</Badge>
                                {l.is_preview && <Badge>Preview</Badge>}
                                <span className="text-xs text-[#5B7290]">
                                  {l.duration_minutes} min</span>
                                {(c.enrolled || l.is_preview) && (
                                  <Link href={learnHref(c.id, l.id)}
                                    className="font-semibold text-[#0077e6] hover:underline">
                                    Open</Link>)}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  )}
              </SectionCard>
              {c.enrolled && (
                <SectionCard title="Announcements">
                  <AnnouncementsList courseId={c.id} />
                </SectionCard>
              )}
            </div>
            <div className="space-y-6">
              <SectionCard title="What you will learn">
                {c.objectives?.length ? (
                  <ul className="space-y-2 text-sm text-[#0a2540]">
                    {c.objectives.map((o) => (
                      <li key={o} className="flex gap-2">
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                        {o}
                      </li>
                    ))}
                  </ul>
                ) : <EmptyNote>No objectives listed.</EmptyNote>}
              </SectionCard>
              <SectionCard title="Prerequisites">
                <p className="whitespace-pre-wrap text-sm text-[#0a2540]">
                  {c.prerequisites_text || "No prerequisites stated."}</p>
                {!!c.prerequisite_courses?.length && (
                  <ul className="mt-3 space-y-1 text-sm">
                    {c.prerequisite_courses.map((p) => (
                      <li key={p.id}>
                        <Link href={courseHref(p.id)}
                          className="font-semibold text-[#0077e6] hover:underline">
                          {p.title}</Link>
                      </li>
                    ))}
                  </ul>
                )}
              </SectionCard>
              {c.completion && (
                <SectionCard title="Completion requirements">
                  <CompletionChecklist data={c.completion} />
                </SectionCard>
              )}
              {!!c.course_materials?.length && (
                <SectionCard title="Course materials">
                  <ul className="space-y-2">
                    {c.course_materials.map((m) => (
                      <MaterialRow key={m.id} material={m} />))}
                  </ul>
                </SectionCard>
              )}
            </div>
          </div>
        </div>
      )}
    </QueryState>
  );
}

/* ---------------------------------------------------------------- player */

function LessonContent({ lesson }: { lesson: Lesson }) {
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const pdfMaterial = lesson.materials.find((m) => m.material_kind === "pdf");
  useEffect(() => {
    let revoke: string | null = null;
    if (lesson.lesson_type === "pdf" && pdfMaterial) {
      fetchObjectUrl(pdfMaterial.download_url)
        .then((u) => { revoke = u; setPdfUrl(u); })
        .catch(() => setPdfUrl(null));
    }
    return () => { if (revoke) URL.revokeObjectURL(revoke); };
  }, [lesson.id, lesson.lesson_type, pdfMaterial]);

  if (lesson.lesson_type === "video" && lesson.video_embed_url) {
    if (lesson.video_provider === "mp4") {
      return (
        <video key={lesson.id} controls className="aspect-video w-full rounded-2xl bg-black"
          src={lesson.video_embed_url}
          data-lesson-video={lesson.id} />
      );
    }
    return (
      <iframe key={lesson.id} title={lesson.title}
        src={lesson.video_embed_url}
        className="aspect-video w-full rounded-2xl bg-black"
        allow="accelerometer; autoplay; encrypted-media; picture-in-picture"
        allowFullScreen />
    );
  }
  if (lesson.lesson_type === "pdf") {
    return pdfUrl ? (
      <iframe title={`${lesson.title} PDF`} src={pdfUrl}
        className="h-[32rem] w-full rounded-2xl border border-[#DCE8F7]" />
    ) : (
      <EmptyNote>
        PDF preview is loading or unavailable — use the download in Resources.
      </EmptyNote>
    );
  }
  if ((lesson.lesson_type === "external" || lesson.lesson_type === "file"
    || lesson.lesson_type === "presentation") && lesson.external_url) {
    return (
      <div className="rounded-2xl bg-[#F5F9FF] p-6 text-center">
        <ExternalLink className="mx-auto h-10 w-10 text-[#0077e6]" aria-hidden />
        <p className="mt-2 text-sm text-[#47617f]">
          This lesson opens an external resource provided by your teacher.</p>
        <a href={lesson.external_url} target="_blank" rel="noreferrer"
          className={`${primaryLinkCls} mt-4`}>
          Open resource <ExternalLink className="h-4 w-4" aria-hidden />
        </a>
        {lesson.content && (
          <p className="mt-4 whitespace-pre-wrap text-left text-sm">{lesson.content}</p>)}
      </div>
    );
  }
  if (lesson.content) {
    // Server-sanitized HTML/text; render as text paragraphs defensively.
    const text = lesson.content.replace(/<[^>]+>/g, "\n")
      .split("\n").map((s) => s.trim()).filter(Boolean);
    return (
      <div className="space-y-3 text-[15px] leading-relaxed text-[#0a2540]">
        {text.map((para, i) => <p key={i}>{para}</p>)}
      </div>
    );
  }
  return <EmptyNote>No content attached to this lesson yet. Check Resources below.</EmptyNote>;
}

export function CoursePlayer({ courseId }: { courseId: string }) {
  const qc = useQueryClient();
  const params = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(
    params.get("lesson"));
  const [tab, setTab] = useState<"info" | "resources" | "discussion" | "notes">("info");
  const [notice, setNotice] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const q = useQuery({
    queryKey: ["lms-learn", courseId],
    queryFn: () => lms<Course>(`/courses/${courseId}/learn`), retry: 1,
  });
  const lessons = useMemo(
    () => (q.data?.modules ?? []).flatMap((m) => m.lessons), [q.data]);
  const lesson = lessons.find((l) => l.id === selectedId)
    ?? lessons.find((l) => l.id === q.data?.progress?.next_lesson_id)
    ?? lessons[0];
  const idx = lesson ? lessons.findIndex((l) => l.id === lesson.id) : -1;

  const noteQ = useQuery({
    queryKey: ["lms-note", courseId, lesson?.id],
    queryFn: () => lms<{ body: string }>(
      `/courses/${courseId}/lessons/${lesson!.id}/note`),
    enabled: !!lesson && tab === "notes", retry: 1,
  });
  const [noteLessonId, setNoteLessonId] = useState<string | null>(null);
  if (lesson && noteQ.data && noteLessonId !== lesson.id) {
    setNoteLessonId(lesson.id);
    setNote(noteQ.data.body ?? "");
  }

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["lms-learn", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-course", courseId] });
    void qc.invalidateQueries({ queryKey: ["lms-my-learning"] });
    void qc.invalidateQueries({ queryKey: ["lms-student-dashboard"] });
    void qc.invalidateQueries({ queryKey: ["lms-certificates"] });
  };
  const complete = useMutation({
    mutationFn: () => post<{
      xp_award?: { awarded: boolean; points: number } | null;
      module_xp_award?: { awarded: boolean; points: number } | null;
      enrollment_status?: string;
    }>(`/courses/${courseId}/lessons/${lesson!.id}/complete`),
    onSuccess: (d) => {
      setErr(null);
      const parts = [xpMessage(d.xp_award), xpMessage(d.module_xp_award)]
        .filter(Boolean);
      setNotice(`Lesson marked complete.${parts.length ? ` ${parts.join(" · ")}.` : ""}${
        d.enrollment_status === "COMPLETED"
          ? " Course complete — your certificate is on the Certificates page." : ""}`);
      invalidate();
    },
    onError: (e: Error) => setErr(e.message),
  });
  const saveNote = useMutation({
    mutationFn: () => put(`/courses/${courseId}/lessons/${lesson!.id}/note`,
      { body: note }),
    onSuccess: () => setNotice("Note saved."),
    onError: (e: Error) => setErr(e.message),
  });
  const heartbeat = useMutation({
    mutationFn: (v: { position: number; duration: number }) =>
      post<{ completed_now: boolean; watch_percent: number }>(
        `/courses/${courseId}/lessons/${lesson!.id}/heartbeat`,
        { position_seconds: Math.floor(v.position),
          duration_seconds: Math.floor(v.duration) }),
    onSuccess: (d) => {
      if (d.completed_now) {
        setNotice("Video watched to 90% — lesson auto-completed. XP awarded.");
        invalidate();
      }
    },
  });

  // Resume position + heartbeat for mp4 lessons.
  useEffect(() => {
    const el = document.querySelector<HTMLVideoElement>(
      `[data-lesson-video="${lesson?.id}"]`);
    videoRef.current = el;
    if (!el || !lesson) return;
    const onMeta = () => {
      if (lesson.video_position_seconds
        && lesson.video_position_seconds < el.duration - 5) {
        el.currentTime = lesson.video_position_seconds;
      }
    };
    let last = 0;
    const onTime = () => {
      if (el.currentTime - last >= 10 && el.duration > 0) {
        last = el.currentTime;
        heartbeat.mutate({ position: el.currentTime, duration: el.duration });
      }
    };
    el.addEventListener("loadedmetadata", onMeta);
    el.addEventListener("timeupdate", onTime);
    return () => {
      el.removeEventListener("loadedmetadata", onMeta);
      el.removeEventListener("timeupdate", onTime);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lesson?.id]);

  return (
    <QueryState q={q}>
      {(c) => !lesson ? (
        <EmptyNote>This course has no lessons yet.</EmptyNote>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <Link href={courseHref(c.id)}
                className="text-sm font-semibold text-[#0077e6] hover:underline">
                ← {c.title}</Link>
              <h2 className="truncate text-xl font-extrabold text-[#0F2A44]">
                {lesson.title}</h2>
            </div>
            {c.progress && (
              <div className="w-56 max-w-full">
                <ProgressBar percent={c.progress.percent}
                  label={`${c.progress.completed_lessons}/${c.progress.total_lessons} lessons`} />
              </div>
            )}
          </div>
          {notice && <Notice tone="success">{notice}</Notice>}
          {err && <Notice tone="error">{err}</Notice>}

          <div className="grid items-start gap-6 lg:grid-cols-3">
            <aside className="sb-card order-2 p-4 lg:order-1"
              aria-label="Course curriculum">
              <h3 className="font-bold text-[#0a2540]">Curriculum</h3>
              <div className="mt-3 space-y-4">
                {(c.modules ?? []).map((m, mi) => (
                  <div key={m.id}>
                    <p className="text-sm font-bold text-[#47617f]">
                      Module {mi + 1}: {m.title}</p>
                    <ul className="mt-1.5 space-y-1">
                      {m.lessons.map((l) => (
                        <li key={l.id}>
                          <button type="button" onClick={() => setSelectedId(l.id)}
                            aria-current={l.id === lesson.id ? "true" : undefined}
                            className={`flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm transition ${
                              l.id === lesson.id
                                ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] font-semibold text-white"
                                : "hover:bg-[#EFF6FF]"}`}>
                            {l.completed
                              ? <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" aria-hidden />
                              : <PlayCircle className="h-4 w-4 shrink-0" aria-hidden />}
                            <span className="min-w-0 flex-1 truncate">{l.title}</span>
                            <span className="shrink-0 text-xs opacity-80">
                              {l.duration_minutes}m</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
              {c.completion && (
                <div className="mt-5 border-t border-[#EFF6FF] pt-4">
                  <h4 className="mb-2 text-sm font-bold text-[#0a2540]">
                    Completion</h4>
                  <CompletionChecklist data={c.completion} />
                </div>
              )}
            </aside>

            <div className="order-1 min-w-0 space-y-4 lg:order-2 lg:col-span-2">
              <section className="sb-card p-5 sm:p-6" aria-label="Lesson content">
                <p className="mb-4 flex flex-wrap items-center gap-2">
                  <Badge>{pretty(lesson.lesson_type)}</Badge>
                  <span className="text-sm text-[#5B7290]">
                    {lesson.duration_minutes} min
                    {lesson.watch_percent ? ` · watched ${Math.round(lesson.watch_percent)}%` : ""}
                  </span>
                  {lesson.completed && <StatusPill status="COMPLETED" />}
                </p>
                <LessonContent lesson={lesson} />
                <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#EFF6FF] pt-4">
                  <Button variant="outline" disabled={idx <= 0}
                    onClick={() => setSelectedId(lessons[idx - 1].id)}>
                    <ChevronLeft className="h-4 w-4" aria-hidden /> Previous
                  </Button>
                  {!lesson.completed && (
                    <Button disabled={complete.isPending}
                      onClick={() => complete.mutate()}>
                      <CheckCircle2 className="h-4 w-4" aria-hidden />
                      {complete.isPending ? "Saving…" : "Mark complete"}
                    </Button>
                  )}
                  <Button variant="outline" disabled={idx >= lessons.length - 1}
                    onClick={() => setSelectedId(lessons[idx + 1].id)}>
                    Next <ChevronRight className="h-4 w-4" aria-hidden />
                  </Button>
                </div>
              </section>

              <section className="sb-card p-5 sm:p-6">
                <div role="tablist" aria-label="Lesson panels"
                  className="flex flex-wrap gap-1 rounded-full border border-[#DCE8F7] bg-[#F5F9FF] p-1">
                  {([["info", "Lesson Info"], ["resources", "Resources"],
                    ["discussion", "Discussion"], ["notes", "Notes"]] as const)
                    .map(([key, label]) => (
                      <button key={key} type="button" role="tab"
                        aria-selected={tab === key} onClick={() => setTab(key)}
                        className={`rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                          tab === key
                            ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                            : "text-[#47617f] hover:bg-white"}`}>
                        {label}
                      </button>
                    ))}
                </div>
                <div className="mt-4">
                  {tab === "info" && (
                    <div className="space-y-3 text-sm text-[#0a2540]">
                      <p><strong>Course:</strong> {c.title}</p>
                      <p><strong>Teacher:</strong> {c.teacher?.full_name}</p>
                      {lesson.lesson_type === "video"
                        && lesson.video_provider !== "mp4" && (
                        <Notice>
                          Watch progress for embedded YouTube/Vimeo videos
                          cannot be tracked automatically — use Mark complete
                          when you finish. MP4 lessons auto-complete at 90%.
                        </Notice>)}
                      <AnnouncementsList courseId={c.id} />
                    </div>
                  )}
                  {tab === "resources" && (
                    lesson.materials.length === 0
                      && !(c.course_materials?.length)
                      ? <EmptyNote>No downloadable resources for this lesson.</EmptyNote>
                      : (
                        <ul className="space-y-2">
                          {lesson.materials.map((m) => (
                            <MaterialRow key={m.id} material={m} />))}
                          {(c.course_materials ?? []).map((m) => (
                            <MaterialRow key={m.id} material={m} />))}
                        </ul>
                      )
                  )}
                  {tab === "discussion" && (
                    <DiscussionPanel courseId={c.id} lessonId={lesson.id} />)}
                  {tab === "notes" && (
                    <div className="space-y-3">
                      {noteQ.isLoading && <Spinner label="Loading your note…" />}
                      <Textarea value={note} rows={6}
                        onChange={(e) => setNote(e.target.value)}
                        placeholder="Your private notes for this lesson…"
                        aria-label="Lesson notes" />
                      <Button disabled={!note.trim() || saveNote.isPending}
                        onClick={() => saveNote.mutate()}>
                        <Save className="h-4 w-4" aria-hidden />
                        {saveNote.isPending ? "Saving…" : "Save note"}
                      </Button>
                    </div>
                  )}
                </div>
              </section>
            </div>
          </div>
        </div>
      )}
    </QueryState>
  );
}

/* ----------------------------------------------------------- live classes */

export function StudentLiveClasses() {
  const [when, setWhen] = useState<"upcoming" | "past">("upcoming");
  const q = useQuery({
    queryKey: ["lms-my-live", when],
    queryFn: () => lms<{ items: LiveClass[] }>(
      `/my-live-classes?when=${when}`),
    retry: 1,
  });
  return (
    <div className="space-y-6">
      <ProviderBanner />
      <SectionCard title="Live Classes"
        subtitle="Classes from your enrolled courses. Join opens 15 minutes before start."
        action={(
          <span className="flex gap-1 rounded-full border border-[#DCE8F7] bg-[#F5F9FF] p-1">
            {(["upcoming", "past"] as const).map((w) => (
              <button key={w} type="button" onClick={() => setWhen(w)}
                aria-pressed={when === w}
                className={`rounded-full px-4 py-1.5 text-sm font-semibold capitalize transition ${
                  when === w
                    ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                    : "text-[#47617f] hover:bg-white"}`}>
                {w}
              </button>
            ))}
          </span>
        )}>
        <QueryState q={q}>
          {(d) => d.items.length === 0 ? (
            <EmptyNote>
              {when === "upcoming"
                ? "No upcoming live classes. Enrol in a course with scheduled classes to see them here."
                : "No past live classes yet."}
            </EmptyNote>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {d.items.map((live) => (
                <LiveClassCard key={live.id} live={live} role="STUDENT" />))}
            </div>
          )}
        </QueryState>
      </SectionCard>
    </div>
  );
}

/* ------------------------------------------------------------ assignments */

export function StudentAssignments() {
  const [tab, setTab] = useState("my");
  const q = useQuery({
    queryKey: ["lms-my-assignments"],
    queryFn: () => lms<{ items: Assignment[] }>("/my-assignments"), retry: 1,
  });
  const tabs: [string, string, (a: Assignment) => boolean][] = [
    ["my", "My Assignments", () => true],
    ["submitted", "Submitted",
      (a) => ["submitted", "under_review", "late"].includes(a.my_status ?? "")],
    ["evaluated", "Evaluated", (a) => a.my_status === "evaluated"],
    ["upcoming", "Upcoming",
      (a) => a.my_status === "pending"
        && new Date(a.deadline).getTime() > Date.now()],
  ];
  return (
    <QueryState q={q}>
      {(d) => {
        const evaluated = d.items.filter(
          (a) => a.my_status === "evaluated").length;
        const pct = d.items.length
          ? (100 * evaluated) / d.items.length : 0;
        const shown = d.items.filter(
          tabs.find(([k]) => k === tab)?.[2] ?? (() => true));
        return (
          <div className="space-y-6">
            <div className="grid gap-4 lg:grid-cols-3">
              <section className="sb-card flex items-center gap-5 p-5">
                <Ring percent={pct} size={104} label="evaluated" />
                <div className="text-sm text-[#47617f]">
                  <p><strong className="text-[#0a2540]">{d.items.length}</strong> assignments</p>
                  <p><strong className="text-[#0a2540]">{evaluated}</strong> evaluated</p>
                  <p><strong className="text-[#0a2540]">
                    {d.items.filter((a) => a.my_status === "pending").length}
                  </strong> pending</p>
                </div>
              </section>
              <div className="grid gap-4 sm:grid-cols-2 lg:col-span-2">
                <StatCard label="Pending" icon={Clock}
                  value={String(d.items.filter(
                    (a) => ["pending", "revision_required"]
                      .includes(a.my_status ?? "")).length)}
                  sub="Includes revisions requested" tone="amber" />
                <StatCard label="Evaluated" icon={CheckCircle2}
                  value={String(evaluated)}
                  sub="Marks and feedback available" tone="green" />
              </div>
            </div>
            <SectionCard title="Assignments"
              subtitle="From your enrolled courses">
              <div role="tablist" aria-label="Assignment filter"
                className="mb-4 flex flex-wrap gap-1 rounded-full border border-[#DCE8F7] bg-[#F5F9FF] p-1">
                {tabs.map(([key, label]) => (
                  <button key={key} type="button" role="tab"
                    aria-selected={tab === key} onClick={() => setTab(key)}
                    className={`rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                      tab === key
                        ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                        : "text-[#47617f] hover:bg-white"}`}>
                    {label}
                  </button>
                ))}
              </div>
              {shown.length === 0
                ? <EmptyNote>No assignments in this view.</EmptyNote>
                : (
                  <div className="grid gap-4 lg:grid-cols-2">
                    {shown.map((a) => (
                      <article key={a.id} className="sb-card min-w-0 p-5">
                        <p className="flex flex-wrap items-center gap-2">
                          <StatusPill status={a.my_status ?? "pending"} />
                          <DemoBadge isDemo={a.is_demo} />
                        </p>
                        <Link href={`/student/lms/assignments/${a.id}`}
                          className="mt-2 block font-bold text-[#0a2540] hover:text-[#0077e6]">
                          {a.title}</Link>
                        <p className="truncate text-sm text-[#5B7290]">{a.course_title}</p>
                        <p className="mt-2 text-sm text-[#47617f]">
                          Due {fmtDateTime(a.deadline)} · Max {a.max_marks} marks
                          {a.my_submission?.marks != null &&
                            ` · You scored ${a.my_submission.marks}`}
                        </p>
                        <span className="mt-4 flex flex-wrap gap-2">
                          <Link href={`/student/lms/assignments/${a.id}`}
                            className={outlineLinkCls}>
                            {a.my_status === "evaluated"
                              ? "View feedback" : "Open assignment"}
                          </Link>
                          <Link
                            href={`/student/assistant?assignment_id=${a.id}&course_id=${a.course_id}`}
                            className={outlineLinkCls}>
                            <Bot className="h-4 w-4" aria-hidden />
                            Ask AI for guidance
                          </Link>
                        </span>
                      </article>
                    ))}
                  </div>
                )}
            </SectionCard>
          </div>
        );
      }}
    </QueryState>
  );
}

export function AssignmentDetail({ assignmentId }: { assignmentId: string }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-assignment", assignmentId],
    queryFn: () => lms<Assignment>(`/assignments/${assignmentId}`), retry: 1,
  });
  const submit = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      if (text.trim()) fd.append("text_body", text);
      if (file) fd.append("file", file);
      return lms(`/assignments/${assignmentId}/submit`,
        { method: "POST", body: fd });
    },
    onSuccess: () => {
      setErr(null); setMsg("Submission saved.");
      void qc.invalidateQueries({ queryKey: ["lms-assignment", assignmentId] });
      void qc.invalidateQueries({ queryKey: ["lms-my-assignments"] });
      void qc.invalidateQueries({ queryKey: ["lms-student-dashboard"] });
    },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <QueryState q={q}>
      {(a) => {
        const sub = a.my_submission;
        const canSubmit = a.my_status !== "evaluated";
        return (
          <div className="space-y-6">
            <SectionCard title={a.title}
              subtitle={`${a.course_title ?? ""} · due ${fmtDateTime(a.deadline)} · max ${a.max_marks} marks`}
              action={<span className="flex gap-2">
                <StatusPill status={a.my_status ?? "pending"} />
                <DemoBadge isDemo={a.is_demo} /></span>}>
              <p className="whitespace-pre-wrap text-sm text-[#0a2540]">
                {a.instructions}</p>
              <p className="mt-3 text-sm text-[#47617f]">
                Submission type: {pretty(a.submission_type)}
                {a.allowed_formats?.length
                  ? ` · allowed formats: ${a.allowed_formats.join(", ")}` : ""}
                {a.allow_update_before_deadline
                  ? " · you can update before the deadline" : ""}
              </p>
              {msg && <div className="mt-4"><Notice tone="success">{msg}</Notice></div>}
              {err && <div className="mt-4"><Notice tone="error">{err}</Notice></div>}
              <div className="mt-4 flex flex-wrap items-center gap-3 rounded-2xl border border-cyan-200 bg-[#EFF6FF] px-4 py-3">
                <Bot className="h-6 w-6 shrink-0 text-[#0077e6]" aria-hidden />
                <p className="min-w-0 flex-1 text-sm text-[#0F2A44]">
                  <strong>Stuck on this assignment?</strong> The AI Teaching
                  Assistant can explain the concepts and guide you with
                  hints — following your teacher&apos;s AI policy for this
                  assignment. Write your submission in your own words.
                </p>
                <Link
                  href={`/student/assistant?assignment_id=${a.id}&course_id=${a.course_id}`}
                  className={primaryLinkCls}>
                  Ask AI for guidance
                </Link>
              </div>
            </SectionCard>

            {sub && (
              <SectionCard title="Your submission"
                subtitle={`Submitted ${fmtDateTime(sub.submitted_at)}${sub.is_late ? " (late)" : ""}`}>
                {sub.text_body && (
                  <p className="whitespace-pre-wrap rounded-xl bg-[#F5F9FF] p-4 text-sm">
                    {sub.text_body}</p>)}
                {sub.has_file && (
                  <p className="mt-3 flex flex-wrap items-center gap-3 text-sm">
                    <FileText className="h-4 w-4 text-[#0077e6]" aria-hidden />
                    {sub.original_filename}
                    <Button variant="outline" onClick={() =>
                      downloadFile(sub.download_url ?? "",
                        sub.original_filename ?? "submission")
                        .catch((e: Error) => setErr(e.message))}>
                      <Download className="h-4 w-4" aria-hidden /> Download
                    </Button>
                  </p>
                )}
                {sub.status === "evaluated" && (
                  <div className="mt-4 rounded-2xl bg-emerald-50 p-4">
                    <p className="font-bold text-emerald-900">
                      Marks: {sub.marks} / {a.max_marks}</p>
                    {sub.feedback && (
                      <p className="mt-1 whitespace-pre-wrap text-sm text-emerald-900">
                        {sub.feedback}</p>)}
                  </div>
                )}
                {sub.status === "revision_required" && sub.feedback && (
                  <div className="mt-4">
                    <Notice tone="warn">
                      Revision requested: {sub.feedback}</Notice>
                  </div>
                )}
              </SectionCard>
            )}

            {canSubmit && (
              <SectionCard title={sub ? "Update submission" : "Submit assignment"}>
                <div className="space-y-3">
                  {a.submission_type !== "file" && (
                    <Field label="Your answer (text)">
                      <Textarea value={text} rows={7}
                        onChange={(e) => setText(e.target.value)}
                        placeholder="Write your submission…" />
                    </Field>
                  )}
                  {a.submission_type !== "text" && (
                    <Field label="Attach a file">
                      <Input type="file"
                        onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
                    </Field>
                  )}
                  <Button disabled={(!text.trim() && !file) || submit.isPending}
                    onClick={() => submit.mutate()}>
                    {submit.isPending ? "Submitting…"
                      : sub ? "Resubmit" : "Submit assignment"}
                  </Button>
                </div>
              </SectionCard>
            )}
          </div>
        );
      }}
    </QueryState>
  );
}

/* ---------------------------------------------------------------- quizzes */

export function StudentQuizzes() {
  const mine = useQuery({
    queryKey: ["lms-my-learning"],
    queryFn: () => lms<{ items: Course[] }>("/my-learning"), retry: 1,
  });
  const results = useQuery({
    queryKey: ["lms-my-quiz-results"],
    queryFn: () => lms<{ items: QuizAttempt[] }>("/my-quiz-results"),
    retry: 1,
  });
  const courseIds = (mine.data?.items ?? [])
    .filter((c) => c.enrollment?.status !== "PENDING_PAYMENT")
    .map((c) => c.id);
  const quizzes = useQuery({
    queryKey: ["lms-student-quizzes", courseIds.join(",")],
    queryFn: async () => {
      const lists = await Promise.all(courseIds.map((id) =>
        lms<{ items: Quiz[] }>(`/courses/${id}/quizzes`)
          .then((d) => d.items).catch(() => [] as Quiz[])));
      return lists.flat();
    },
    enabled: !!mine.data, retry: 1,
  });
  return (
    <div className="space-y-6">
      <SectionCard title="Quizzes"
        subtitle="Published quizzes from your enrolled courses">
        {mine.isLoading || quizzes.isLoading
          ? <Spinner label="Loading quizzes…" />
          : quizzes.isError
            ? <Notice tone="error">{(quizzes.error as Error).message}</Notice>
            : (quizzes.data ?? []).length === 0
              ? <EmptyNote>No quizzes in your enrolled courses yet.</EmptyNote>
              : (
                <div className="grid gap-4 lg:grid-cols-2">
                  {(quizzes.data ?? []).map((quiz) => (
                    <article key={quiz.id} className="sb-card min-w-0 p-5">
                      <p className="flex flex-wrap items-center gap-2">
                        {quiz.passed
                          ? <StatusPill status="COMPLETED" />
                          : <Badge tone="amber">
                              {quiz.attempts_remaining ?? 0} attempt(s) left</Badge>}
                        <DemoBadge isDemo={quiz.is_demo} />
                      </p>
                      <Link href={`/student/lms/quizzes/${quiz.id}`}
                        className="mt-2 block font-bold text-[#0a2540] hover:text-[#0077e6]">
                        {quiz.title}</Link>
                      <p className="truncate text-sm text-[#5B7290]">{quiz.course_title}</p>
                      <p className="mt-2 flex flex-wrap gap-x-4 text-sm text-[#47617f]">
                        <span className="inline-flex items-center gap-1">
                          <Timer className="h-4 w-4 text-[#0077e6]" aria-hidden />
                          {quiz.duration_minutes} min</span>
                        <span>{quiz.questions_count} questions</span>
                        <span>Pass {quiz.pass_percent}%</span>
                        {quiz.best_percent != null && (
                          <span>Best {Math.round(quiz.best_percent)}%</span>)}
                      </p>
                      <Link href={`/student/lms/quizzes/${quiz.id}`}
                        className={`${primaryLinkCls} mt-4`}>
                        {quiz.passed ? "View / retry" : "Open quiz"}
                      </Link>
                    </article>
                  ))}
                </div>
              )}
      </SectionCard>
      <SectionCard title="My Results">
        <QueryState q={results}>
          {(d) => d.items.length === 0
            ? <EmptyNote>No submitted attempts yet.</EmptyNote>
            : (
              <ul className="space-y-2">
                {d.items.map((r) => (
                  <li key={r.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F5F9FF] px-4 py-3">
                    <span className="min-w-0">
                      <span className="block truncate font-semibold text-[#0a2540]">
                        {r.quiz_title}</span>
                      <span className="block text-xs text-[#5B7290]">
                        {fmtDateTime(r.submitted_at)} · {pretty(r.grading_status)}</span>
                    </span>
                    <strong className="text-[#0077e6]">
                      {r.percent != null
                        ? `${Math.round(r.percent)}%${r.passed ? " · Passed" : " · Not passed"}`
                        : "Awaiting grading"}
                    </strong>
                  </li>
                ))}
              </ul>
            )}
        </QueryState>
      </SectionCard>
    </div>
  );
}

export function QuizPage({ quizId }: { quizId: string }) {
  const qc = useQueryClient();
  const [attempt, setAttempt] = useState<QuizAttempt | null>(null);
  const [result, setResult] = useState<QuizAttempt | null>(null);
  const [answers, setAnswers] = useState<Record<string,
    { selected?: number; text?: string }>>({});
  const [current, setCurrent] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  const q = useQuery({
    queryKey: ["lms-quiz", quizId],
    queryFn: () => lms<Quiz>(`/quizzes/${quizId}`), retry: 1,
  });
  const start = useMutation({
    mutationFn: () => post<QuizAttempt>(`/quizzes/${quizId}/attempts`),
    onSuccess: (d) => {
      setErr(null); setResult(null); setAttempt(d);
      setAnswers({}); setCurrent(0); setConfirming(false);
    },
    onError: (e: Error) => setErr(e.message),
  });
  const submit = useMutation({
    mutationFn: () => post<QuizAttempt>(
      `/quiz-attempts/${attempt!.id}/submit`,
      { answers: (attempt!.questions ?? []).map((qq) => ({
        question_id: qq.id,
        selected_option_index: answers[qq.id]?.selected ?? null,
        text_answer: answers[qq.id]?.text ?? null,
      })) }),
    onSuccess: (d) => {
      setErr(null); setResult(d); setAttempt(null); setConfirming(false);
      void qc.invalidateQueries({ queryKey: ["lms-quiz", quizId] });
      void qc.invalidateQueries({ queryKey: ["lms-my-quiz-results"] });
      void qc.invalidateQueries({ queryKey: ["lms-student-dashboard"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  useEffect(() => {
    if (!attempt?.deadline) return;
    const tick = () => setSecondsLeft(Math.max(0,
      Math.floor((new Date(attempt.deadline!).getTime() - Date.now()) / 1000)));
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, [attempt?.deadline]);

  const questions = attempt?.questions ?? [];
  const question = questions[current];
  const answered = questions.filter((qq) =>
    answers[qq.id]?.selected !== undefined
    || (answers[qq.id]?.text ?? "").trim()).length;

  return (
    <QueryState q={q}>
      {(quiz) => (
        <div className="space-y-6">
          <SectionCard title={quiz.title}
            subtitle={`${quiz.course_title ?? ""} · ${quiz.questions_count} questions · ${quiz.duration_minutes} minutes · pass ${quiz.pass_percent}%`}
            action={<DemoBadge isDemo={quiz.is_demo} />}>
            {quiz.description && (
              <p className="whitespace-pre-wrap text-sm">{quiz.description}</p>)}
            <p className="mt-2 text-sm text-[#47617f]">
              Attempts used {quiz.attempts_used ?? 0} of {quiz.max_attempts}
              {quiz.best_percent != null
                && ` · best ${Math.round(quiz.best_percent)}%`}
              {quiz.passed && " · passed"}
              {` · results: ${pretty(quiz.results_visibility)}`}
            </p>
            {err && <div className="mt-4"><Notice tone="error">{err}</Notice></div>}
            {!attempt && !result && (
              <Button className="mt-4"
                disabled={(quiz.attempts_remaining ?? 0) <= 0 || start.isPending}
                onClick={() => start.mutate()}>
                <ClipboardCheck className="h-4 w-4" aria-hidden />
                {start.isPending ? "Starting…"
                  : (quiz.attempts_remaining ?? 0) <= 0
                    ? "No attempts remaining" : "Start attempt"}
              </Button>
            )}
          </SectionCard>

          {attempt && question && (
            <SectionCard title={`Question ${current + 1} of ${questions.length}`}
              subtitle={`${question.points} point(s) · ${pretty(question.question_type)}`}
              action={secondsLeft != null && (
                <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-bold ${
                  secondsLeft < 60
                    ? "bg-red-100 text-red-800" : "bg-[#EFF6FF] text-[#0077e6]"}`}>
                  <Timer className="h-4 w-4" aria-hidden />
                  {Math.floor(secondsLeft / 60)}:
                  {String(secondsLeft % 60).padStart(2, "0")}
                </span>
              )}>
              <div className="mb-4 flex flex-wrap gap-1.5" role="navigation"
                aria-label="Question navigation">
                {questions.map((qq, i) => (
                  <button key={qq.id} type="button" onClick={() => setCurrent(i)}
                    aria-label={`Go to question ${i + 1}`}
                    aria-current={i === current ? "true" : undefined}
                    className={`h-9 w-9 rounded-full text-sm font-bold transition ${
                      i === current
                        ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                        : answers[qq.id]?.selected !== undefined
                          || (answers[qq.id]?.text ?? "").trim()
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-[#EFF6FF] text-[#47617f] hover:bg-[#dbeafe]"}`}>
                    {i + 1}
                  </button>
                ))}
              </div>
              <p className="font-semibold text-[#0a2540]">{question.prompt}</p>
              {question.question_type === "short_answer" ? (
                <Textarea className="mt-3" rows={4}
                  value={answers[question.id]?.text ?? ""}
                  onChange={(e) => setAnswers((a) => ({
                    ...a, [question.id]: { text: e.target.value } }))}
                  placeholder="Write your answer…"
                  aria-label="Your answer" />
              ) : (
                <div className="mt-3 space-y-2" role="radiogroup"
                  aria-label="Answer options">
                  {question.options.map((opt, i) => (
                    <label key={i}
                      className={`flex cursor-pointer items-center gap-3 rounded-xl border px-4 py-3 text-sm transition ${
                        answers[question.id]?.selected === i
                          ? "border-[#00c2ff] bg-[#EFF6FF] font-semibold"
                          : "border-[#DCE8F7] hover:bg-[#F5F9FF]"}`}>
                      <input type="radio" name={`q-${question.id}`}
                        checked={answers[question.id]?.selected === i}
                        onChange={() => setAnswers((a) => ({
                          ...a, [question.id]: { selected: i } }))} />
                      {opt}
                    </label>
                  ))}
                </div>
              )}
              <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
                <Button variant="outline" disabled={current === 0}
                  onClick={() => setCurrent(current - 1)}>
                  <ChevronLeft className="h-4 w-4" aria-hidden /> Previous
                </Button>
                <span className="text-sm text-[#47617f]">
                  {answered}/{questions.length} answered</span>
                {current < questions.length - 1 ? (
                  <Button variant="outline"
                    onClick={() => setCurrent(current + 1)}>
                    Next <ChevronRight className="h-4 w-4" aria-hidden />
                  </Button>
                ) : confirming ? (
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">
                      Submit {answered}/{questions.length} answered?</span>
                    <Button disabled={submit.isPending}
                      onClick={() => submit.mutate()}>
                      {submit.isPending ? "Submitting…" : "Yes, submit"}
                    </Button>
                    <Button variant="ghost"
                      onClick={() => setConfirming(false)}>Keep editing</Button>
                  </span>
                ) : (
                  <Button onClick={() => setConfirming(true)}>
                    Submit quiz</Button>
                )}
              </div>
            </SectionCard>
          )}

          {result && (
            <SectionCard title="Your result">
              {result.grading_status === "pending_manual" ? (
                <Notice tone="warn">
                  Submitted. Short-answer questions are awaiting manual
                  grading by your teacher, so your final score and pass
                  status are not available yet.
                </Notice>
              ) : !result.results_visible ? (
                <Notice>
                  Submitted. Results for this quiz are{" "}
                  {pretty(quiz.results_visibility).toLowerCase()} and are not
                  shown to students.
                </Notice>
              ) : (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-5">
                    <Ring percent={result.percent ?? 0} size={110} label="score" />
                    <div>
                      <p className="text-lg font-extrabold text-[#0F2A44]">
                        {result.score_points} / {result.max_points} points</p>
                      <p className={result.passed
                        ? "font-semibold text-emerald-700"
                        : "font-semibold text-red-700"}>
                        {result.passed ? "Passed" : "Not passed yet"}</p>
                      {xpMessage(result.xp_award) && (
                        <p className="mt-1 inline-flex items-center gap-1 font-bold text-amber-600">
                          <Zap className="h-4 w-4" aria-hidden />
                          {xpMessage(result.xp_award)}</p>)}
                    </div>
                  </div>
                  <ul className="space-y-2">
                    {result.answers.map((a, i) => (
                      <li key={a.question_id}
                        className="rounded-xl bg-[#F5F9FF] px-4 py-3 text-sm">
                        <strong>Question {i + 1}:</strong>{" "}
                        {a.is_correct == null ? "graded manually"
                          : a.is_correct ? "correct" : "incorrect"}
                        {a.awarded_points != null
                          && ` · ${a.awarded_points} point(s)`}
                        {a.grader_feedback && (
                          <span className="block text-[#47617f]">
                            Feedback: {a.grader_feedback}</span>)}
                        {a.explanation && (
                          <span className="block text-[#47617f]">
                            {a.explanation}</span>)}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {(quiz.attempts_remaining ?? 0) > 0 && (
                <Button className="mt-4" variant="outline"
                  disabled={start.isPending} onClick={() => start.mutate()}>
                  Attempt again
                </Button>
              )}
            </SectionCard>
          )}
        </div>
      )}
    </QueryState>
  );
}

/* ----------------------------------------------------------- certificates */

export function StudentCertificates() {
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-certificates"],
    queryFn: () => lms<{ items: Certificate[] }>("/certificates/mine"),
    retry: 1,
  });
  return (
    <SectionCard title="Certificates"
      subtitle="Issued automatically when you meet a course's completion requirements">
      {err && <div className="mb-4"><Notice tone="error">{err}</Notice></div>}
      <QueryState q={q}>
        {(d) => d.items.length === 0 ? (
          <EmptyNote>
            No certificates yet. Complete a course to earn your first one.
          </EmptyNote>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {d.items.map((cert) => (
              <article key={cert.id}
                className="overflow-hidden rounded-3xl border border-[#DCE8F7] bg-white shadow-[0_10px_30px_rgba(4,42,110,0.08)]">
                <div className="sb-navy-bg p-5 text-center text-white">
                  <Award className="mx-auto h-12 w-12 text-[#00c2ff] drop-shadow-[0_0_12px_rgba(0,194,255,0.8)]" aria-hidden />
                  <p className="mt-2 text-xs font-bold uppercase tracking-widest text-cyan-200">
                    Certificate of completion</p>
                </div>
                <div className="p-5 text-center">
                  <h3 className="font-extrabold text-[#0F2A44]">{cert.course_title}</h3>
                  <p className="mt-1 text-sm text-[#47617f]">
                    Awarded to {cert.name_on_certificate}</p>
                  <p className="mt-1 text-xs text-[#5B7290]">
                    Issued {fmtDate(cert.issued_at)} · ID {cert.verification_id}</p>
                  <p className="mt-2"><StatusPill status={cert.status} /></p>
                  {cert.status === "revoked" && cert.revoke_reason && (
                    <p className="mt-2 text-xs text-red-700">{cert.revoke_reason}</p>)}
                  <div className="mt-4 flex flex-wrap justify-center gap-2">
                    {cert.status === "valid" && (
                      <Button onClick={() => downloadFile(cert.download_url,
                        `certificate-${cert.verification_id}.pdf`)
                        .catch((e: Error) => setErr(e.message))}>
                        <Download className="h-4 w-4" aria-hidden /> Download PDF
                      </Button>
                    )}
                    <Link href={`/verify-certificate/${cert.verification_id}`}
                      className={outlineLinkCls}>
                      <ShieldCheck className="h-4 w-4" aria-hidden /> Verify
                    </Link>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </QueryState>
    </SectionCard>
  );
}

/* ------------------------------------------------------------ discussions */

export function StudentDiscussions() {
  const params = useSearchParams();
  const [courseId, setCourseId] = useState(params.get("course") ?? "");
  const mine = useQuery({
    queryKey: ["lms-my-learning"],
    queryFn: () => lms<{ items: Course[] }>("/my-learning"), retry: 1,
  });
  const courses = (mine.data?.items ?? [])
    .filter((c) => c.enrollment?.status !== "PENDING_PAYMENT");
  const active = courseId || courses[0]?.id || "";
  return (
    <SectionCard title="Discussions"
      subtitle="Course discussion boards for your enrolled courses">
      {mine.isLoading ? <Spinner label="Loading your courses…" />
        : courses.length === 0
          ? <EmptyNote>Enrol in a course to join its discussions.</EmptyNote>
          : (
            <div className="space-y-4">
              <Field label="Course">
                <Select value={active} aria-label="Course"
                  onChange={(e) => setCourseId(e.target.value)}>
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>{c.title}</option>))}
                </Select>
              </Field>
              {active && <DiscussionPanel courseId={active} />}
            </div>
          )}
    </SectionCard>
  );
}

/* --------------------------------------------------------------- progress */

export function StudentProgress() {
  const dash = useQuery({
    queryKey: ["lms-student-dashboard"],
    queryFn: () => lms<StudentDashboard>("/dashboard/student"), retry: 1,
  });
  const attendance = useQuery({
    queryKey: ["lms-my-attendance"],
    queryFn: () => lms<{
      percent: number | null; marked: number; attended: number;
      by_status: Record<string, number>;
      history: { live_class_id: string; title: string; course_id: string;
        starts_at: string; status: string; note?: string | null }[];
    }>("/my-attendance"),
    retry: 1,
  });
  const mine = useQuery({
    queryKey: ["lms-my-learning"],
    queryFn: () => lms<{ items: Course[] }>("/my-learning"), retry: 1,
  });
  return (
    <div className="space-y-6">
      <QueryState q={dash}>
        {(d) => (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <section className="sb-card flex items-center gap-4 p-5">
              <Ring percent={d.overall_progress_percent} size={92}
                label="overall" />
              <p className="text-sm text-[#47617f]">
                Average progress across {d.enrolled_courses} enrolled course(s)</p>
            </section>
            <StatCard label="Learning hours" icon={Clock}
              value={String(d.learning_time.total_hours)}
              sub={d.learning_time.method} />
            <StatCard label="Total XP" icon={Trophy}
              value={d.total_xp.toLocaleString()}
              href="/student/achievements" sub="See achievements" tone="amber" />
            <StatCard label="Certificates" icon={Award}
              value={String(d.certificates)}
              href="/student/lms/certificates" sub="Download & verify"
              tone="green" />
          </div>
        )}
      </QueryState>

      <SectionCard title="Course progress">
        <QueryState q={mine}>
          {(d) => d.items.length === 0
            ? <EmptyNote>No enrolled courses yet.</EmptyNote>
            : (
              <ul className="space-y-3">
                {d.items.map((c) => (
                  <li key={c.id}
                    className="rounded-2xl bg-[#F5F9FF] px-4 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Link href={courseHref(c.id)}
                        className="min-w-0 truncate font-semibold text-[#0a2540] hover:text-[#0077e6]">
                        {c.title}</Link>
                      <span className="flex items-center gap-2">
                        <StatusPill status={c.enrollment?.status ?? "ACTIVE"} />
                        <Link href={learnHref(c.id)}
                          className="text-sm font-semibold text-[#0077e6] hover:underline">
                          Continue</Link>
                      </span>
                    </div>
                    {c.progress && (
                      <div className="mt-2">
                        <ProgressBar percent={c.progress.percent}
                          label={`${c.progress.completed_lessons}/${c.progress.total_lessons} lessons`} />
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
        </QueryState>
      </SectionCard>

      <SectionCard title="Attendance"
        subtitle="Teacher-marked attendance for live classes (excused sessions are excluded from the percentage)">
        <QueryState q={attendance}>
          {(a) => (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-5">
                <Ring percent={a.percent ?? 0} size={104} label="attendance" />
                <div className="grid grid-cols-2 gap-x-8 gap-y-1 text-sm sm:grid-cols-4">
                  {(["present", "late", "absent", "excused"] as const).map((s) => (
                    <p key={s} className="flex items-center gap-2">
                      <CalendarCheck className="h-4 w-4 text-[#0077e6]" aria-hidden />
                      {pretty(s)}: <strong>{a.by_status[s] ?? 0}</strong>
                    </p>
                  ))}
                </div>
              </div>
              {a.history.length === 0
                ? <EmptyNote>No attendance marked yet.</EmptyNote>
                : (
                  <ul className="space-y-2">
                    {a.history.map((h) => (
                      <li key={h.live_class_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F5F9FF] px-4 py-3 text-sm">
                        <span className="min-w-0">
                          <span className="block truncate font-semibold text-[#0a2540]">
                            {h.title}</span>
                          <span className="block text-xs text-[#5B7290]">
                            {fmtDateTime(h.starts_at)}
                            {h.note ? ` · ${h.note}` : ""}</span>
                        </span>
                        <StatusPill status={h.status} />
                      </li>
                    ))}
                  </ul>
                )}
            </div>
          )}
        </QueryState>
      </SectionCard>
    </div>
  );
}
