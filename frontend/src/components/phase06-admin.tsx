"use client";
/** Phase 06 admin LMS management + public certificate verification. */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Award, BarChart3, BookOpen, CalendarClock, CheckCircle2, ClipboardCheck,
  Flag, GraduationCap, Search, ShieldCheck, Trash2, Users, XCircle,
} from "lucide-react";
import { fmtDate, fmtDateTime } from "@/lib/phase02";
import {
  EmptyNote, outlineLinkCls, SectionCard, StatCard,
} from "@/components/role-shell";
import { Badge, Button, Field, Input } from "@/components/ui";
import {
  DemoBadge, Notice, QueryState, StatusPill,
} from "@/components/phase06";
import {
  del, lms, patch, post, pretty, type AdminDashboard, type Category,
  type Certificate, type Course,
} from "@/lib/phase06";

/* ------------------------------------------------------------ review queue */

function CourseReview() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("pending_approval");
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-admin-courses", status],
    queryFn: () => lms<{ items: Course[] }>(
      `/admin/courses${status ? `?status=${status}` : ""}`),
    retry: 1,
  });
  const act = useMutation({
    mutationFn: ({ id, verb }: { id: string; verb: string }) =>
      post(`/admin/courses/${id}/${verb}`,
        verb === "reject" || verb === "suspend"
          ? { reason: reasons[id] ?? "" } : {}),
    onSuccess: (_d, v) => {
      setErr(null); setMsg(`Course ${pretty(v.verb)} done. Teacher notified.`);
      void qc.invalidateQueries({ queryKey: ["lms-admin-courses"] });
      void qc.invalidateQueries({ queryKey: ["lms-admin-dashboard"] });
    },
    onError: (e: Error) => { setMsg(null); setErr(e.message); },
  });
  return (
    <div className="space-y-4">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <div className="flex flex-wrap gap-1" role="tablist"
        aria-label="Course status">
        {["pending_approval", "published", "suspended", "rejected",
          "draft", "archived", ""].map((s) => (
          <button key={s || "all"} type="button" role="tab"
            aria-selected={status === s} onClick={() => setStatus(s)}
            className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition ${
              status === s
                ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                : "bg-[#F5F9FF] text-[#47617f] hover:bg-[#EFF6FF]"}`}>
            {s ? pretty(s) : "All"}
          </button>
        ))}
      </div>
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No courses in this state.</EmptyNote>
          : (
            <div className="space-y-3">
              {d.items.map((c) => (
                <article key={c.id} className="sb-card min-w-0 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="flex flex-wrap items-center gap-2">
                        <StatusPill status={c.lms_status} />
                        <DemoBadge isDemo={c.is_demo} />
                        {c.category && <Badge>{c.category.name}</Badge>}
                      </p>
                      <h3 className="mt-2 font-bold text-[#0a2540]">{c.title}</h3>
                      <p className="line-clamp-2 text-sm text-[#47617f]">
                        {c.description}</p>
                      <p className="mt-1 text-sm text-[#5B7290]">
                        {c.teacher?.full_name} · {c.lessons_count} lessons ·{" "}
                        {c.enrolled_count} enrolled ·{" "}
                        {c.is_free ? "Free" : `PKR ${c.price_pkr.toLocaleString()}`}
                      </p>
                      {c.moderation_note && (
                        <p className="mt-1 text-sm text-amber-800">
                          Moderation note: {c.moderation_note}</p>)}
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <Input value={reasons[c.id] ?? ""}
                      aria-label="Reason for reject or suspend"
                      placeholder="Reason (required to reject / suspend)"
                      className="min-w-56 flex-1"
                      onChange={(e) => setReasons((r) => ({
                        ...r, [c.id]: e.target.value }))} />
                    {(c.lms_status === "pending_approval"
                      || c.lms_status === "suspended") && (
                      <Button disabled={act.isPending}
                        onClick={() => act.mutate(
                          { id: c.id, verb: "approve" })}>
                        <CheckCircle2 className="h-4 w-4" aria-hidden /> Approve
                      </Button>
                    )}
                    {c.lms_status === "pending_approval" && (
                      <Button variant="danger"
                        disabled={!(reasons[c.id] ?? "").trim()
                          || act.isPending}
                        onClick={() => act.mutate(
                          { id: c.id, verb: "reject" })}>
                        <XCircle className="h-4 w-4" aria-hidden /> Reject
                      </Button>
                    )}
                    {c.lms_status === "published" && (
                      <Button variant="danger"
                        disabled={!(reasons[c.id] ?? "").trim()
                          || act.isPending}
                        onClick={() => act.mutate(
                          { id: c.id, verb: "suspend" })}>
                        Suspend</Button>
                    )}
                    {c.lms_status === "suspended" && (
                      <Button variant="outline" disabled={act.isPending}
                        onClick={() => act.mutate(
                          { id: c.id, verb: "restore" })}>
                        Restore</Button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* --------------------------------------------------------------- categories */

function CategoriesAdmin() {
  const qc = useQueryClient();
  const [form, setForm] = useState({ name: "", description: "",
    sort_order: "0" });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-admin-categories"],
    queryFn: () => lms<{ items: Category[] }>(
      "/categories?include_inactive=true"),
    retry: 1,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["lms-admin-categories"] });
    void qc.invalidateQueries({ queryKey: ["lms-categories"] });
    void qc.invalidateQueries({ queryKey: ["lms-admin-dashboard"] });
  };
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
        <h3 className="font-bold text-[#0a2540]">New category</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <Field label="Name">
            <Input value={form.name} aria-label="Category name"
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="Description">
            <Input value={form.description} aria-label="Category description"
              onChange={(e) => setForm(
                { ...form, description: e.target.value })} />
          </Field>
          <Field label="Sort order">
            <Input type="number" value={form.sort_order}
              aria-label="Sort order"
              onChange={(e) => setForm(
                { ...form, sort_order: e.target.value })} />
          </Field>
        </div>
        <Button className="mt-3"
          disabled={form.name.trim().length < 2 || run.isPending}
          onClick={() => run.mutate(async () => {
            await post("/admin/categories", {
              name: form.name, description: form.description || null,
              sort_order: Number(form.sort_order) || 0, is_active: true,
            });
            setForm({ name: "", description: "", sort_order: "0" });
            setMsg("Category created.");
          })}>
          Create category</Button>
      </section>
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No categories yet.</EmptyNote>
          : (
            <ul className="space-y-2">
              {d.items.map((c) => (
                <li key={c.id}
                  className="flex flex-wrap items-center gap-3 rounded-xl bg-[#F5F9FF] px-4 py-3">
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-[#0a2540]">
                      {c.name}
                      {!c.is_active && (
                        <Badge tone="grey"> inactive</Badge>)}</span>
                    <span className="block truncate text-xs text-[#5B7290]">
                      {c.slug} · sort {c.sort_order}
                      {c.description ? ` · ${c.description}` : ""}</span>
                  </span>
                  <Button variant="outline" disabled={run.isPending}
                    onClick={() => run.mutate(async () => {
                      const name = window.prompt("Category name", c.name);
                      if (name) {
                        await patch(`/admin/categories/${c.id}`, { name });
                        setMsg("Category renamed.");
                      }
                    })}>Rename</Button>
                  <Button variant="outline" disabled={run.isPending}
                    onClick={() => run.mutate(async () => {
                      await patch(`/admin/categories/${c.id}`,
                        { is_active: !c.is_active });
                      setMsg(c.is_active
                        ? "Category deactivated." : "Category activated.");
                    })}>
                    {c.is_active ? "Deactivate" : "Activate"}</Button>
                  <Button variant="ghost" aria-label="Delete category"
                    disabled={run.isPending}
                    onClick={() => {
                      if (window.confirm(`Delete category "${c.name}"?`)) {
                        run.mutate(async () => {
                          await del(`/admin/categories/${c.id}`);
                          setMsg("Category deleted.");
                        });
                      }
                    }}>
                    <Trash2 className="h-4 w-4" aria-hidden /></Button>
                </li>
              ))}
            </ul>
          )}
      </QueryState>
    </div>
  );
}

/* ----------------------------------------------------------------- reports */

interface Report {
  id: string; target_type: string; target_id: string; reason: string;
  status: string; reporter_name?: string | null; created_at: string;
  target_title?: string | null; target_body?: string | null;
}
function ReportsAdmin() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("open");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-admin-reports", status],
    queryFn: () => lms<{ items: Report[] }>(
      `/admin/reports${status ? `?status=${status}` : ""}`),
    retry: 1,
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      post(`/admin/reports/${id}/decision`, { decision }),
    onSuccess: (_d, v) => {
      setErr(null); setMsg(`Report ${pretty(v.decision)} applied.`);
      void qc.invalidateQueries({ queryKey: ["lms-admin-reports"] });
      void qc.invalidateQueries({ queryKey: ["lms-admin-dashboard"] });
    },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <div className="space-y-4">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <div className="flex flex-wrap gap-1" role="tablist"
        aria-label="Report status">
        {["open", "resolved", "dismissed", ""].map((s) => (
          <button key={s || "all"} type="button" role="tab"
            aria-selected={status === s} onClick={() => setStatus(s)}
            className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition ${
              status === s
                ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                : "bg-[#F5F9FF] text-[#47617f] hover:bg-[#EFF6FF]"}`}>
            {s ? pretty(s) : "All"}
          </button>
        ))}
      </div>
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No reports in this state.</EmptyNote>
          : (
            <div className="space-y-3">
              {d.items.map((r) => (
                <article key={r.id} className="sb-card min-w-0 p-5">
                  <p className="flex flex-wrap items-center gap-2">
                    <Badge tone="amber">{pretty(r.target_type)}</Badge>
                    <StatusPill status={r.status} />
                    <span className="text-xs text-[#5B7290]">
                      {fmtDateTime(r.created_at)}
                      {r.reporter_name ? ` · reported by ${r.reporter_name}` : ""}
                    </span>
                  </p>
                  {r.target_title && (
                    <h3 className="mt-2 font-bold text-[#0a2540]">
                      {r.target_title}</h3>)}
                  {r.target_body && (
                    <p className="mt-1 line-clamp-3 text-sm text-[#47617f]">
                      {r.target_body}</p>)}
                  <p className="mt-2 flex items-start gap-2 text-sm">
                    <Flag className="mt-0.5 h-4 w-4 shrink-0 text-red-600" aria-hidden />
                    {r.reason}
                  </p>
                  {r.status.toLowerCase() === "open" && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {(["hide", "remove", "resolve", "dismiss"] as const)
                        .map((decision) => (
                          <Button key={decision}
                            variant={decision === "remove"
                              ? "danger" : "outline"}
                            disabled={decide.isPending}
                            onClick={() => decide.mutate(
                              { id: r.id, decision })}>
                            {pretty(decision)}
                          </Button>
                        ))}
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* ------------------------------------------------------------- certificates */

function CertificatesAdmin() {
  const qc = useQueryClient();
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["lms-admin-certificates"],
    queryFn: () => lms<{ items: (Certificate & {
      student_name?: string })[] }>("/admin/certificates"),
    retry: 1,
  });
  const revoke = useMutation({
    mutationFn: (id: string) => post(
      `/admin/certificates/${id}/revoke`, { reason: reasons[id] ?? "" }),
    onSuccess: () => {
      setErr(null); setMsg("Certificate revoked. Verification now shows revoked.");
      void qc.invalidateQueries({ queryKey: ["lms-admin-certificates"] });
      void qc.invalidateQueries({ queryKey: ["lms-admin-dashboard"] });
    },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <div className="space-y-4">
      {msg && <Notice tone="success">{msg}</Notice>}
      {err && <Notice tone="error">{err}</Notice>}
      <QueryState q={q}>
        {(d) => d.items.length === 0
          ? <EmptyNote>No certificates issued yet.</EmptyNote>
          : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[44rem] text-left text-sm">
                <thead>
                  <tr className="border-b border-[#EFF6FF] text-[#5B7290]">
                    <th className="py-2 pr-3 font-semibold">Certificate</th>
                    <th className="py-2 pr-3 font-semibold">Course</th>
                    <th className="py-2 pr-3 font-semibold">Issued</th>
                    <th className="py-2 pr-3 font-semibold">Status</th>
                    <th className="py-2 font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((cert) => (
                    <tr key={cert.id} className="border-b border-[#F5F9FF]">
                      <td className="py-2.5 pr-3">
                        <span className="block font-semibold text-[#0a2540]">
                          {cert.name_on_certificate}</span>
                        <span className="block text-xs text-[#5B7290]">
                          {cert.verification_id}</span>
                      </td>
                      <td className="py-2.5 pr-3">{cert.course_title}</td>
                      <td className="py-2.5 pr-3">{fmtDate(cert.issued_at)}</td>
                      <td className="py-2.5 pr-3">
                        <StatusPill status={cert.status} /></td>
                      <td className="py-2.5">
                        {cert.status === "valid" ? (
                          <span className="flex flex-wrap gap-2">
                            <Input value={reasons[cert.id] ?? ""}
                              aria-label="Revoke reason"
                              placeholder="Revoke reason (required)"
                              className="min-w-44 flex-1"
                              onChange={(e) => setReasons((r) => ({
                                ...r, [cert.id]: e.target.value }))} />
                            <Button variant="danger"
                              disabled={!(reasons[cert.id] ?? "").trim()
                                || revoke.isPending}
                              onClick={() => revoke.mutate(cert.id)}>
                              Revoke</Button>
                          </span>
                        ) : (
                          <span className="text-xs text-red-700">
                            {cert.revoke_reason}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </QueryState>
    </div>
  );
}

/* -------------------------------------------------------------------- page */

const ADMIN_TABS = [
  ["overview", "Overview"], ["review", "Course Review"],
  ["categories", "Categories"], ["reports", "Reported Content"],
  ["certificates", "Certificates"],
] as const;

export function AdminLms() {
  const [tab, setTab] = useState<string>("overview");
  const q = useQuery({
    queryKey: ["lms-admin-dashboard"],
    queryFn: () => lms<AdminDashboard>("/dashboard/admin"), retry: 1,
  });
  return (
    <div className="space-y-6">
      <QueryState q={q}>
        {(d) => (
          <>
            <Notice tone={d.moderation_enabled ? "warn" : "info"}>
              Course moderation is{" "}
              <strong>{d.moderation_enabled ? "enabled" : "disabled"}</strong>
              {d.moderation_enabled
                ? " — verified teacher publishes wait in the review queue for admin approval."
                : " — verified teachers publish directly; unverified teachers stay in draft."}
            </Notice>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard label="Review queue" icon={ClipboardCheck}
                value={String(d.course_review_queue.length)}
                sub="Courses pending approval" tone="amber" />
              <StatCard label="Enrolments" icon={Users}
                value={String(d.enrollments.total)}
                sub={`${d.enrollments.active} active · ${d.enrollments.completed} completed · ${d.enrollments.pending_payment} pending payment`} />
              <StatCard label="Reported content" icon={Flag}
                value={String(d.reported_content.open)}
                sub={`${d.reported_content.total} total reports`} tone="amber" />
              <StatCard label="Certificates" icon={Award}
                value={String(d.certificates.valid)}
                sub={`${d.certificates.revoked} revoked`} tone="green" />
              <StatCard label="Assignments" icon={BookOpen}
                value={String(d.assignments.total)}
                sub={`${d.assignments.published} published · ${d.assignments.submissions} submissions · ${d.assignments.pending_evaluation} pending evaluation`} />
              <StatCard label="Live classes" icon={CalendarClock}
                value={String(d.live_classes.total)}
                sub={`${d.live_classes.upcoming} upcoming · ${d.live_classes.cancelled} cancelled`} />
              <StatCard label="Categories" icon={GraduationCap}
                value={String(d.categories)} sub="Course categories" />
              <StatCard label="Learning analytics" icon={BarChart3}
                value={String(d.learning_analytics.lessons_completed)}
                sub={`lessons completed · ${d.learning_analytics.course_quiz_attempts} quiz attempts · ${d.learning_analytics.course_completions} course completions`} />
            </div>
            <p className="text-sm text-[#47617f]">
              Courses by status:{" "}
              {Object.entries(d.courses_by_status)
                .map(([k, v]) => `${pretty(k)} ${v}`).join(" · ")}
            </p>
          </>
        )}
      </QueryState>

      <div role="tablist" aria-label="LMS management"
        className="flex flex-wrap gap-1 rounded-2xl border border-[#DCE8F7] bg-white p-1.5">
        {ADMIN_TABS.map(([key, label]) => (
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
        ADMIN_TABS.find(([k]) => k === tab)?.[1] ?? "LMS"}>
        {tab === "overview" && (
          <div className="grid gap-3 sm:grid-cols-2">
            {([
              ["review", "Course review queue",
                "Approve, reject, suspend and restore courses"],
              ["categories", "Categories",
                "Create, rename, deactivate course categories"],
              ["reports", "Reported content",
                "Hide or remove reported discussions and courses"],
              ["certificates", "Certificates",
                "List issued certificates and revoke with a reason"],
            ] as const).map(([key, label, sub]) => (
              <button key={key} type="button" onClick={() => setTab(key)}
                className="sb-card sb-card-hover p-5 text-left">
                <span className="block font-bold text-[#0a2540]">{label}</span>
                <span className="mt-1 block text-sm text-[#47617f]">{sub}</span>
              </button>
            ))}
          </div>
        )}
        {tab === "review" && <CourseReview />}
        {tab === "categories" && <CategoriesAdmin />}
        {tab === "reports" && <ReportsAdmin />}
        {tab === "certificates" && <CertificatesAdmin />}
      </SectionCard>
    </div>
  );
}

/* ------------------------------------------------- public verification */

export function VerifyCertificate({ verificationId }: {
  verificationId?: string;
}) {
  const router = useRouter();
  const [code, setCode] = useState(verificationId ?? "");
  const q = useQuery({
    queryKey: ["lms-verify", verificationId],
    queryFn: () => lms<{
      verification_id: string; valid: boolean; status: string;
      name_on_certificate?: string; course_title?: string;
      issued_at?: string;
    }>(`/certificates/verify/${encodeURIComponent(verificationId!)}`),
    enabled: !!verificationId, retry: false,
  });
  return (
    <div className="mx-auto w-full max-w-xl space-y-6 px-4 py-10">
      <section className="sb-navy-bg overflow-hidden rounded-3xl p-6 text-center text-white shadow-[0_18px_40px_rgba(2,11,46,0.35)] sm:p-8">
        <ShieldCheck className="mx-auto h-14 w-14 text-[#00c2ff] drop-shadow-[0_0_14px_rgba(0,194,255,0.8)]" aria-hidden />
        <h1 className="mt-3 text-2xl font-extrabold">
          Verify a SkillBridge certificate</h1>
        <p className="mt-2 text-sm text-blue-100/90">
          Enter the verification ID printed on the certificate
          (for example SB-XXXXXXXXXXXX). Only minimal details are shown.
        </p>
        <form className="mt-5 flex flex-wrap justify-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (code.trim()) {
              router.push(`/verify-certificate/${encodeURIComponent(code.trim())}`);
            }
          }}>
          <Input value={code} aria-label="Verification ID"
            onChange={(e) => setCode(e.target.value)}
            placeholder="SB-…" className="min-w-56 flex-1 bg-white" />
          <Button type="submit" disabled={!code.trim()}>
            <Search className="h-4 w-4" aria-hidden /> Verify
          </Button>
        </form>
      </section>

      {verificationId && q.isLoading && (
        <SectionCard title="Checking…">
          <p className="text-sm text-[#47617f]">Verifying {verificationId}…</p>
        </SectionCard>
      )}
      {verificationId && q.isError && (
        <SectionCard title="Certificate not found">
          <Notice tone="error">
            No certificate matches ID {verificationId}. Check the ID and try
            again — this certificate cannot be confirmed as genuine.
          </Notice>
        </SectionCard>
      )}
      {q.data && (
        <SectionCard title={q.data.valid
          ? "Valid certificate" : "Certificate revoked"}>
          <div className="space-y-3 text-center">
            {q.data.valid
              ? <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" aria-hidden />
              : <XCircle className="mx-auto h-12 w-12 text-red-600" aria-hidden />}
            <p>
              <StatusPill status={q.data.status} />
            </p>
            <dl className="space-y-1 text-sm">
              <div><dt className="inline font-semibold">Awarded to: </dt>
                <dd className="inline">{q.data.name_on_certificate}</dd></div>
              <div><dt className="inline font-semibold">Course: </dt>
                <dd className="inline">{q.data.course_title}</dd></div>
              <div><dt className="inline font-semibold">Issued: </dt>
                <dd className="inline">{fmtDate(q.data.issued_at)}</dd></div>
              <div><dt className="inline font-semibold">Verification ID: </dt>
                <dd className="inline">{q.data.verification_id}</dd></div>
            </dl>
            {!q.data.valid && (
              <Notice tone="error">
                This certificate has been revoked and is no longer valid.
              </Notice>)}
          </div>
        </SectionCard>
      )}
      <p className="text-center">
        <Link href="/" className={outlineLinkCls}>Back to SkillBridge AI</Link>
      </p>
    </div>
  );
}
