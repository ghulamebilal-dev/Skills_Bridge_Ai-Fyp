"use client";
/** Phase 02 shared dashboard components. Real API data only, honest empty
 * states, Lucide icons, reduced-motion safe (CSS transitions only). */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity, Bell, CalendarClock, Camera, Check, Clock, Eye, Lock,
  Plus, ShieldAlert, ShieldCheck, Sparkles, Trash2, User, X,
  type LucideIcon,
} from "lucide-react";
import { api, clearTokens, LEVELS, levelLabel, type User as ApiUser } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  avatarSrc, fmtDate, fmtDateTime, PROFILE_PATH, WEEKDAYS,
  type ActivityItem, type AvailabilitySlot, type NotificationItem,
  type Phase02Dashboard, type Phase02Profile, type Role,
  type SeriesPoint, type VerificationRequest,
} from "@/lib/phase02";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, ROLE_LABEL, SectionCard,
} from "@/components/role-shell";
import {
  Button, ErrorState, Field, Input, Select, Spinner, StatusBadge, Textarea,
} from "@/components/ui";

export function usePhase02Dashboard() {
  return useQuery({
    queryKey: ["phase02-dashboard"],
    queryFn: () => api<Phase02Dashboard>("/phase02/dashboard"),
    retry: 1,
  });
}

export function Notice({ children, tone = "info" }: {
  children: React.ReactNode; tone?: "info" | "error" | "success";
}) {
  const cls = tone === "error"
    ? "border-red-200 bg-red-50 text-red-800"
    : tone === "success"
      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
      : "border-[#c9def7] bg-[#eff6ff] text-[#062a6e]";
  return (
    <p role={tone === "error" ? "alert" : "status"}
      className={`rounded-2xl border px-4 py-3 text-sm font-medium ${cls}`}>
      {children}
    </p>
  );
}

export function DashboardState({ q, children }: {
  q: ReturnType<typeof usePhase02Dashboard>; children: (d: Phase02Dashboard) => React.ReactNode;
}) {
  if (q.isLoading) return <Spinner label="Loading your dashboard…" />;
  if (q.isError || !q.data) {
    return <ErrorState message={(q.error as Error)?.message ?? "Could not load your dashboard."}
      onRetry={() => void q.refetch()} />;
  }
  return <>{children(q.data)}</>;
}

/* ---------------- Welcome banner ---------------- */

export function WelcomeBanner({ name, tagline, children }: {
  name: string; tagline: string; children?: React.ReactNode;
}) {
  const first = name.replace(/\s*\(Demo\)\s*/g, "").trim() || name;
  return (
    <section aria-label="Welcome"
      className="relative overflow-hidden rounded-3xl border border-[#c9def7] bg-gradient-to-r from-[#e3f2ff] via-[#eff6ff] to-white shadow-[0_14px_36px_rgba(4,42,110,0.10)]">
      <div className="relative z-10 max-w-xl p-6 sm:p-8 md:max-w-[54%]">
        <h2 className="text-2xl font-extrabold text-[#0a2540] sm:text-3xl">
          Welcome Back, {first}!
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-[#33507a] sm:text-base">{tagline}</p>
        {children && <div className="mt-5 flex flex-wrap items-center gap-3">{children}</div>}
      </div>
      {/* Phase 01 hero crop asset, decorative. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/hero-illustration.png" alt="" aria-hidden draggable={false}
        className="sb-hero-img pointer-events-none absolute right-0 top-1/2 hidden h-[115%] w-[48%] -translate-y-1/2 object-cover opacity-90 [mask-image:linear-gradient(to_right,transparent,black_28%)] md:block" />
    </section>
  );
}

/* ---------------- Charts (blue palette, SVG) ---------------- */

function chartEmpty(label: string) {
  return <EmptyNote>No {label} data yet. Activity will chart here as it happens.</EmptyNote>;
}

export function LineChart({ series, label, format }: {
  series: SeriesPoint[]; label: string; format?: (v: number) => string;
}) {
  const pts = (series ?? []).filter((p) => Number.isFinite(p.value));
  if (pts.length === 0 || pts.every((p) => p.value === 0)) return chartEmpty(label);
  const w = 560, h = 210, padX = 30, padTop = 18, padBottom = 28;
  const max = Math.max(...pts.map((p) => p.value), 1);
  const x = (i: number) => padX + (pts.length === 1 ? (w - padX * 2) / 2
    : (i * (w - padX * 2)) / (pts.length - 1));
  const y = (v: number) => padTop + (1 - v / max) * (h - padTop - padBottom);
  const line = pts.map((p, i) => `${x(i)},${y(p.value)}`).join(" ");
  const area = `${padX},${h - padBottom} ${line} ${x(pts.length - 1)},${h - padBottom}`;
  const fmt = format ?? ((v: number) => String(v));
  return (
    <figure className="min-w-0">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img"
        aria-label={`${label}: ${pts.map((p) => `${p.label} ${fmt(p.value)}`).join(", ")}`}>
        <defs>
          <linearGradient id="p02-line-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#0090ff" stopOpacity="0.32" />
            <stop offset="100%" stopColor="#00c2ff" stopOpacity="0.04" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75, 1].map((f) => (
          <line key={f} x1={padX} x2={w - padX}
            y1={padTop + (1 - f) * (h - padTop - padBottom)}
            y2={padTop + (1 - f) * (h - padTop - padBottom)}
            stroke="#DCE8F7" strokeWidth="1" />
        ))}
        <polygon points={area} fill="url(#p02-line-fill)" />
        <polyline points={line} fill="none" stroke="#0077ff" strokeWidth="3"
          strokeLinejoin="round" strokeLinecap="round" />
        {pts.map((p, i) => (
          <g key={`${p.label}-${i}`}>
            <circle cx={x(i)} cy={y(p.value)} r="4.5" fill="#fff" stroke="#0077ff" strokeWidth="2.5" />
            <text x={x(i)} y={y(p.value) - 10} textAnchor="middle" fontSize="11"
              fontWeight="700" fill="#0F2A44">{fmt(p.value)}</text>
            <text x={x(i)} y={h - 8} textAnchor="middle" fontSize="11" fill="#5B7290">
              {p.label}</text>
          </g>
        ))}
      </svg>
    </figure>
  );
}

export function BarChart({ series, label, format }: {
  series: SeriesPoint[]; label: string; format?: (v: number) => string;
}) {
  const pts = (series ?? []).filter((p) => Number.isFinite(p.value));
  if (pts.length === 0 || pts.every((p) => p.value === 0)) return chartEmpty(label);
  const w = 560, h = 210, padX = 30, padTop = 22, padBottom = 28;
  const max = Math.max(...pts.map((p) => p.value), 1);
  const step = (w - padX * 2) / pts.length;
  const barW = Math.min(46, step * 0.55);
  const fmt = format ?? ((v: number) => String(v));
  return (
    <figure className="min-w-0">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img"
        aria-label={`${label}: ${pts.map((p) => `${p.label} ${fmt(p.value)}`).join(", ")}`}>
        <defs>
          <linearGradient id="p02-bar-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#00b4ff" />
            <stop offset="100%" stopColor="#0077ff" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75, 1].map((f) => (
          <line key={f} x1={padX} x2={w - padX}
            y1={padTop + (1 - f) * (h - padTop - padBottom)}
            y2={padTop + (1 - f) * (h - padTop - padBottom)}
            stroke="#DCE8F7" strokeWidth="1" />
        ))}
        {pts.map((p, i) => {
          const bh = ((h - padTop - padBottom) * p.value) / max;
          const bx = padX + step * i + (step - barW) / 2;
          const by = h - padBottom - bh;
          return (
            <g key={`${p.label}-${i}`}>
              <rect x={bx} y={by} width={barW} height={Math.max(bh, p.value ? 3 : 0)}
                rx="6" fill={i === pts.length - 1 ? "#2563EB" : "url(#p02-bar-fill)"} />
              <text x={bx + barW / 2} y={by - 6} textAnchor="middle" fontSize="11"
                fontWeight="700" fill="#0F2A44">{fmt(p.value)}</text>
              <text x={bx + barW / 2} y={h - 8} textAnchor="middle" fontSize="11" fill="#5B7290">
                {p.label}</text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

/* ---------------- Activity + notifications ---------------- */

export function ActivityList({ items, empty }: {
  items: ActivityItem[]; empty?: string;
}) {
  if (!items?.length) {
    return <EmptyNote>{empty ?? "No recent activity yet. Your latest actions will appear here."}</EmptyNote>;
  }
  return (
    <ul className="space-y-1">
      {items.slice(0, 8).map((a, i) => (
        <li key={`${a.created_at}-${i}`} className="flex gap-3 rounded-xl px-2 py-2.5 transition hover:bg-[#F5F9FF]">
          <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#EFF6FF] text-[#0077e6]">
            <Activity className="h-4.5 w-4.5" aria-hidden />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold text-[#0F2A44]">{a.title}</span>
            {a.detail && <span className="block truncate text-xs text-[#5B7290]">{a.detail}</span>}
            <span className="block text-[11px] text-[#5B7290]">{fmtDateTime(a.created_at)}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function NotificationsCard({ items, unread }: {
  items: NotificationItem[]; unread: number;
}) {
  const queryClient = useQueryClient();
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    void queryClient.invalidateQueries({ queryKey: ["notifications-page"] });
  };
  const markRead = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: invalidate,
  });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: invalidate,
  });
  return (
    <SectionCard title="Notifications"
      subtitle={unread > 0 ? `${unread} unread` : "You're all caught up"}
      action={(
        <span className="flex items-center gap-3">
          {unread > 0 && (
            <button type="button" disabled={markAll.isPending}
              onClick={() => markAll.mutate()}
              className="text-sm font-semibold text-[#0077e6] hover:underline">
              Mark all read</button>)}
          <Link href="/notifications"
            className="text-sm font-semibold text-[#0077e6] hover:underline">
            View All</Link>
        </span>
      )}>
      {!items?.length ? (
        <EmptyNote>No notifications yet. Updates about your account will appear here.</EmptyNote>
      ) : (
        <ul className="space-y-1">
          {items.slice(0, 5).map((n) => (
            <li key={n.id}
              className={`flex gap-3 rounded-xl px-2 py-2.5 ${n.is_read ? "" : "bg-[#F5F9FF]"}`}>
              <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#EFF6FF] text-[#0077e6]">
                <Bell className="h-4.5 w-4.5" aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold text-[#0F2A44]">{n.title}</span>
                {n.body && <span className="block truncate text-xs text-[#5B7290]">{n.body}</span>}
                <span className="mt-0.5 flex items-center gap-3 text-[11px] text-[#5B7290]">
                  <span>{fmtDateTime(n.created_at)}</span>
                  {n.link && <Link href={n.link}
                    className="font-semibold text-[#0077e6] hover:underline">Open</Link>}
                  {!n.is_read && (
                    <button type="button" disabled={markRead.isPending}
                      onClick={() => markRead.mutate(n.id)}
                      className="font-semibold text-[#0077e6] hover:underline">
                      Mark read</button>)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

/* ---------------- Verification ---------------- */

export function VerificationPill({ status }: { status?: string | null }) {
  const s = (status ?? "PENDING").toUpperCase();
  if (s === "VERIFIED" || s === "APPROVED") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800">
        <ShieldCheck className="h-3.5 w-3.5" aria-hidden /> Verified
      </span>
    );
  }
  if (s === "REJECTED") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-red-100 px-3 py-1 text-xs font-bold text-red-800">
        <ShieldAlert className="h-3.5 w-3.5" aria-hidden /> Rejected
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-900">
      <Clock className="h-3.5 w-3.5" aria-hidden /> {s.replaceAll("_", " ")}
    </span>
  );
}

export function VerificationBanner({ status, note, profileHref, roleLabel }: {
  status?: string | null; note?: string | null; profileHref: string; roleLabel: string;
}) {
  const s = (status ?? "PENDING").toUpperCase();
  if (s === "VERIFIED" || s === "APPROVED") {
    return (
      <section aria-label="Verification status"
        className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-emerald-200 bg-emerald-50 p-5">
        <p className="flex items-center gap-2.5 font-bold text-emerald-900">
          <ShieldCheck className="h-6 w-6 text-emerald-600" aria-hidden />
          Verified {roleLabel}
          <span className="text-sm font-medium text-emerald-800">
            Your profile is approved and visible to students.</span>
        </p>
        <VerificationPill status={status} />
      </section>
    );
  }
  const rejected = s === "REJECTED";
  return (
    <section aria-label="Verification status"
      className={`rounded-3xl border p-5 sm:p-6 ${rejected
        ? "border-red-200 bg-red-50" : "border-amber-200 bg-amber-50"}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className={`flex items-center gap-2.5 font-bold ${rejected ? "text-red-900" : "text-amber-950"}`}>
          {rejected
            ? <ShieldAlert className="h-6 w-6 text-red-600" aria-hidden />
            : <Clock className="h-6 w-6 text-amber-600" aria-hidden />}
          {rejected ? "Verification rejected" : "Verification pending"}
        </p>
        <VerificationPill status={status} />
      </div>
      <p className={`mt-2 max-w-2xl text-sm ${rejected ? "text-red-800" : "text-amber-900"}`}>
        {rejected
          ? "An administrator reviewed your profile and could not approve it yet. Update your profile using the reason below, then it can be reviewed again."
          : "Your profile is waiting for administrator verification. Students can find and book you once it is approved — keep your profile complete in the meantime."}
      </p>
      {note && (
        <p className={`mt-3 rounded-2xl bg-white/70 px-4 py-3 text-sm ${rejected ? "text-red-900" : "text-amber-950"}`}>
          <strong>{rejected ? "Reason: " : "Note: "}</strong>{note}
        </p>
      )}
      <Link href={profileHref} className={`${outlineLinkCls} mt-4`}>
        <User className="h-4 w-4" aria-hidden /> Review my profile
      </Link>
    </section>
  );
}

/* ---------------- Profile completion ring ---------------- */

export function ProfileCompletionRing({ percent, size = 92 }: {
  percent: number; size?: number;
}) {
  const pct = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  const r = (size - 12) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}
      role="img" aria-label={`Profile ${Math.round(pct)}% complete`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none"
          stroke="#DCE8F7" strokeWidth="9" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none"
          stroke="url(#p02-ring)" strokeWidth="9" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct / 100)}
          className="transition-all motion-reduce:transition-none" />
        <defs>
          <linearGradient id="p02-ring" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#00b4ff" />
            <stop offset="100%" stopColor="#0077ff" />
          </linearGradient>
        </defs>
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-lg font-extrabold text-[#0F2A44]">
        {Math.round(pct)}%
      </span>
    </div>
  );
}

/* ---------------- Quick links + placeholder ---------------- */

export function QuickLinks({ links }: {
  links: { href: string; label: string; icon: LucideIcon; sub?: string }[];
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {links.map(({ href, label, icon: Icon, sub }) => (
        <Link key={href} href={href}
          className="sb-card sb-card-hover flex items-center gap-3 p-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]">
            <Icon className="h-5 w-5" aria-hidden />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-bold text-[#0F2A44]">{label}</span>
            {sub && <span className="block truncate text-xs text-[#5B7290]">{sub}</span>}
          </span>
        </Link>
      ))}
    </div>
  );
}

export function PlaceholderPage({ title, body }: { title: string; body: string }) {
  return (
    <SectionCard title={title} subtitle="Coming in a later phase">
      <div className="flex flex-col items-start gap-3">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-900">
          <Sparkles className="h-3.5 w-3.5" aria-hidden /> Later phase
        </span>
        <p className="max-w-2xl text-sm text-[#33507a]">{body}</p>
      </div>
    </SectionCard>
  );
}

/* ---------------- Availability editor ---------------- */

export function AvailabilityEditor() {
  const queryClient = useQueryClient();
  const q = useQuery({
    queryKey: ["phase02-availability"],
    queryFn: () => api<{ slots: AvailabilitySlot[] }>("/phase02/availability"),
    retry: 1,
  });
  const [draft, setDraft] = useState<AvailabilitySlot[] | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const slots = draft ?? q.data?.slots ?? [];
  const save = useMutation({
    mutationFn: (next: AvailabilitySlot[]) => api<{ slots: AvailabilitySlot[] }>(
      "/phase02/availability", { method: "PUT", body: JSON.stringify({ slots: next }) }),
    onSuccess: (r) => {
      setDraft(r.slots ?? slots);
      setNotice({ tone: "success", text: "Availability saved." });
      void queryClient.invalidateQueries({ queryKey: ["phase02-availability"] });
      void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not save availability." }),
  });
  const update = (i: number, patch: Partial<AvailabilitySlot>) =>
    setDraft(slots.map((s, j) => (j === i ? { ...s, ...patch } : s)));
  const submit = () => {
    setNotice(null);
    for (const s of slots) {
      if (!s.start || !s.end || s.start >= s.end) {
        setNotice({ tone: "error",
          text: `Check your ${WEEKDAYS[s.weekday]} slot: the end time must be after the start time.` });
        return;
      }
    }
    save.mutate(slots);
  };
  if (q.isLoading) return <Spinner label="Loading your availability…" />;
  if (q.isError) {
    return <ErrorState message={(q.error as Error).message}
      onRetry={() => void q.refetch()} />;
  }
  return (
    <div className="space-y-4">
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      {slots.length === 0 && (
        <EmptyNote>
          No weekly slots yet. Add the days and times you are available so
          students can book you.
        </EmptyNote>
      )}
      <ul className="space-y-3">
        {slots.map((s, i) => (
          <li key={i} className="grid items-end gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4 sm:grid-cols-[1fr_auto_auto_auto]">
            <Field label="Day">
              <Select value={s.weekday} aria-label={`Slot ${i + 1} day`}
                onChange={(e) => update(i, { weekday: Number(e.target.value) })}>
                {WEEKDAYS.map((d, di) => <option key={d} value={di}>{d}</option>)}
              </Select>
            </Field>
            <Field label="Start">
              <Input type="time" value={s.start} aria-label={`Slot ${i + 1} start time`}
                onChange={(e) => update(i, { start: e.target.value })} />
            </Field>
            <Field label="End">
              <Input type="time" value={s.end} aria-label={`Slot ${i + 1} end time`}
                onChange={(e) => update(i, { end: e.target.value })} />
            </Field>
            <Button type="button" variant="outline"
              aria-label={`Remove ${WEEKDAYS[s.weekday]} slot`}
              onClick={() => setDraft(slots.filter((_, j) => j !== i))}>
              <Trash2 className="h-4 w-4" aria-hidden /> Remove
            </Button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-3">
        <Button type="button" variant="outline"
          onClick={() => setDraft([...slots, { weekday: 0, start: "09:00", end: "17:00" }])}>
          <Plus className="h-4 w-4" aria-hidden /> Add slot
        </Button>
        <Button type="button" disabled={save.isPending} onClick={submit}>
          <CalendarClock className="h-4 w-4" aria-hidden />
          {save.isPending ? "Saving…" : "Save availability"}
        </Button>
      </div>
    </div>
  );
}

/* ---------------- Profile form (per role) ---------------- */

type FieldKind = "text" | "textarea" | "number" | "level" | "csv" | "mode" | "tel";
interface FieldDef { key: string; label: string; kind: FieldKind; hint?: string; wide?: boolean }

const ROLE_FIELDS: Record<Role, FieldDef[]> = {
  STUDENT: [
    { key: "academic_level", label: "Academic level", kind: "level" },
    { key: "institution", label: "Institution", kind: "text" },
    { key: "subjects_interests", label: "Subjects of interest (comma separated)", kind: "csv", wide: true },
    { key: "preferred_language", label: "Preferred language", kind: "text" },
    { key: "goals", label: "Learning goals", kind: "textarea", wide: true },
  ],
  TEACHER: [
    { key: "headline", label: "Headline", kind: "text", wide: true },
    { key: "qualifications", label: "Qualifications", kind: "textarea", wide: true },
    { key: "expertise", label: "Expertise", kind: "text", wide: true },
    { key: "experience_years", label: "Experience (years)", kind: "number" },
    { key: "hourly_price_pkr", label: "Hourly price (PKR)", kind: "number" },
    { key: "languages", label: "Languages", kind: "text" },
    { key: "city", label: "City", kind: "text" },
    { key: "teaching_mode", label: "Teaching mode", kind: "mode" },
    { key: "bio", label: "Bio", kind: "textarea", wide: true },
  ],
  RESEARCHER: [
    { key: "headline", label: "Headline", kind: "text", wide: true },
    { key: "institution", label: "Institution", kind: "text" },
    { key: "academic_background", label: "Academic background", kind: "textarea", wide: true },
    { key: "publications", label: "Publications", kind: "textarea", wide: true },
    { key: "research_interests", label: "Research interests (comma separated)", kind: "csv", wide: true },
    { key: "expertise", label: "Expertise", kind: "text", wide: true },
    { key: "experience_years", label: "Experience (years)", kind: "number" },
    { key: "languages", label: "Languages", kind: "text" },
    { key: "bio", label: "Bio", kind: "textarea", wide: true },
  ],
  PSYCHOLOGIST: [
    { key: "qualifications", label: "Qualifications", kind: "textarea", wide: true },
    { key: "license_number", label: "License / registration number", kind: "text" },
    { key: "specialization", label: "Specialization", kind: "text" },
    { key: "experience_years", label: "Experience (years)", kind: "number" },
    { key: "session_fee_pkr", label: "Session fee (PKR)", kind: "number" },
    { key: "languages", label: "Languages", kind: "text" },
    { key: "bio", label: "Bio", kind: "textarea", wide: true },
  ],
  ADMIN: [],
};

const TIMEZONES = ["Asia/Karachi", "Asia/Dubai", "Asia/Kolkata", "Europe/London", "America/New_York", "UTC"];

function AvatarBlock({ profile }: { profile: Phase02Profile }) {
  const { refreshUser } = useAuth();
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [removed, setRemoved] = useState(false);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const src = preview ?? (removed ? null : avatarSrc(profile.avatar_url));
  const initials = profile.full_name.split(" ").filter(Boolean)
    .slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
  const done = async (text: string) => {
    setMsg({ tone: "success", text });
    await refreshUser();
    void queryClient.invalidateQueries({ queryKey: ["phase02-profile"] });
  };
  const upload = async (file: File) => {
    setBusy(true); setMsg(null);
    setPreview(URL.createObjectURL(file));
    try {
      const form = new FormData();
      form.append("file", file);
      await api<{ avatar_url: string }>("/auth/me/avatar", { method: "POST", body: form });
      setRemoved(false);
      await done("Profile photo updated.");
    } catch (e) {
      setPreview(null);
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Upload failed." });
    } finally { setBusy(false); }
  };
  const remove = async () => {
    setBusy(true); setMsg(null);
    try {
      await api("/phase02/avatar", { method: "DELETE" });
      setPreview(null); setRemoved(true);
      await done("Profile photo removed.");
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Could not remove photo." });
    } finally { setBusy(false); }
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-4">
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src} alt="Your profile photo" width={80} height={80}
            className="h-20 w-20 rounded-full object-cover ring-4 ring-[#EFF6FF]" />
        ) : (
          <span aria-hidden className="flex h-20 w-20 items-center justify-center rounded-full bg-[#0B5ED7] text-2xl font-bold text-white">
            {initials}
          </span>
        )}
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" disabled={busy}
              onClick={() => fileRef.current?.click()}>
              <Camera className="h-4 w-4" aria-hidden />
              {busy ? "Working…" : src ? "Replace photo" : "Upload photo"}
            </Button>
            {src && (
              <Button type="button" variant="ghost" disabled={busy}
                onClick={() => void remove()}>
                <Trash2 className="h-4 w-4" aria-hidden /> Remove
              </Button>
            )}
          </div>
          <p className="text-xs text-[#5B7290]">Shown in the top bar and on your public profile where applicable.</p>
        </div>
        <input ref={fileRef} type="file" accept="image/*" className="hidden"
          aria-label="Choose a profile photo"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void upload(f);
            e.target.value = "";
          }} />
      </div>
      {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
    </div>
  );
}

export function ProfileForm({ role, only, showAvatar = true }: {
  role: Role; only?: string[]; showAvatar?: boolean;
}) {
  const { refreshUser } = useAuth();
  const queryClient = useQueryClient();
  const q = useQuery({
    queryKey: ["phase02-profile"],
    queryFn: () => api<Phase02Profile>("/phase02/profile"),
    retry: 1,
  });
  const [draft, setDraft] = useState<Record<string, string> | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const profile = q.data;
  const fields = (ROLE_FIELDS[role] ?? []).filter((f) => !only || only.includes(f.key));
  const showCommon = !only;

  const valueOf = (key: string): string => {
    if (draft && key in draft) return draft[key];
    const v = profile?.[key];
    if (Array.isArray(v)) return v.join(", ");
    return v == null ? "" : String(v);
  };
  const set = (key: string, value: string) =>
    setDraft((d) => ({ ...(d ?? {}), [key]: value }));

  const save = useMutation({
    mutationFn: () => {
      if (!profile) throw new Error("Profile not loaded yet.");
      const payload: Record<string, unknown> = { ...profile };
      delete payload.email; delete payload.role;
      delete payload.avatar_url; delete payload.id; delete payload.user_id;
      delete payload.created_at; delete payload.updated_at;
      delete payload.verification_status; delete payload.verification_note;
      const all: FieldDef[] = [
        ...(showCommon ? [
          { key: "full_name", label: "", kind: "text" as const },
          { key: "phone", label: "", kind: "tel" as const },
          { key: "timezone", label: "", kind: "text" as const },
        ] : []),
        ...fields,
      ];
      for (const f of all) {
        const raw = valueOf(f.key).trim();
        if (f.kind === "number") payload[f.key] = raw === "" ? null : Number(raw);
        else if (f.kind === "csv") payload[f.key] = raw.split(",").map((s) => s.trim()).filter(Boolean);
        else payload[f.key] = raw === "" ? null : raw;
      }
      if (showCommon && !String(payload.full_name ?? "").trim()) {
        throw new Error("Enter your full name.");
      }
      return api<Phase02Profile>("/phase02/profile", {
        method: "PUT", body: JSON.stringify(payload),
      });
    },
    onSuccess: async () => {
      setDraft(null);
      setNotice({ tone: "success", text: "Profile saved. Your changes are live." });
      await refreshUser();
      void queryClient.invalidateQueries({ queryKey: ["phase02-profile"] });
      void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not save your profile." }),
  });

  if (q.isLoading) return <Spinner label="Loading your profile…" />;
  if (q.isError || !profile) {
    return <ErrorState message={(q.error as Error)?.message ?? "Could not load your profile."}
      onRetry={() => void q.refetch()} />;
  }

  const renderField = (f: FieldDef) => {
    const v = valueOf(f.key);
    if (f.kind === "textarea") {
      return <Textarea rows={4} value={v} onChange={(e) => set(f.key, e.target.value)} />;
    }
    if (f.kind === "level") {
      return (
        <Select value={v} onChange={(e) => set(f.key, e.target.value)}>
          <option value="">Select level</option>
          {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          {v && !LEVELS.some((l) => l.code === v) && <option value={v}>{levelLabel(v)}</option>}
        </Select>
      );
    }
    if (f.kind === "mode") {
      return (
        <Select value={v || "ONLINE"} onChange={(e) => set(f.key, e.target.value)}>
          <option value="ONLINE">Online</option>
          <option value="IN_PERSON">In person</option>
          <option value="HYBRID">Hybrid</option>
        </Select>
      );
    }
    return (
      <Input type={f.kind === "number" ? "number" : f.kind === "tel" ? "tel" : "text"}
        min={f.kind === "number" ? 0 : undefined}
        value={v} onChange={(e) => set(f.key, e.target.value)} />
    );
  };

  return (
    <div className="space-y-6">
      {showAvatar && (
        <SectionCard title="Profile photo">
          <AvatarBlock profile={profile} />
        </SectionCard>
      )}
      <SectionCard title={only ? "Details" : "Profile details"}
        subtitle="Changes save to your account and apply across SkillBridge.">
        <form className="space-y-4"
          onSubmit={(e) => { e.preventDefault(); setNotice(null); save.mutate(); }}>
          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
          {profile.verification_status && (
            <p className="flex flex-wrap items-center gap-2 text-sm text-[#33507a]">
              Verification <VerificationPill status={profile.verification_status} />
              {profile.verification_note && <span>{profile.verification_note}</span>}
            </p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            {showCommon && (
              <>
                <Field label="Full name">
                  <Input autoComplete="name" value={valueOf("full_name")}
                    onChange={(e) => set("full_name", e.target.value)} />
                </Field>
                <Field label="Email (cannot be changed here)">
                  <Input type="email" disabled value={profile.email} />
                </Field>
                <Field label="Phone">
                  <Input type="tel" autoComplete="tel" value={valueOf("phone")}
                    onChange={(e) => set("phone", e.target.value)} />
                </Field>
                <Field label="Timezone">
                  <Input list="p02-timezones" value={valueOf("timezone")}
                    onChange={(e) => set("timezone", e.target.value)} />
                  <datalist id="p02-timezones">
                    {TIMEZONES.map((tz) => <option key={tz} value={tz} />)}
                  </datalist>
                </Field>
              </>
            )}
            {fields.map((f) => (
              <div key={f.key} className={f.wide ? "sm:col-span-2" : ""}>
                <Field label={f.label}>{renderField(f)}</Field>
                {f.hint && <p className="mt-1 text-xs text-[#5B7290]">{f.hint}</p>}
              </div>
            ))}
          </div>
          <Button type="submit" disabled={save.isPending}>
            <Check className="h-4 w-4" aria-hidden />
            {save.isPending ? "Saving…" : "Save profile"}
          </Button>
        </form>
      </SectionCard>
    </div>
  );
}

/* ---------------- Change password + settings ---------------- */

export function ChangePasswordForm() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const change = useMutation({
    mutationFn: () => api("/phase02/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: current, new_password: next }),
    }),
    onSuccess: () => {
      setCurrent(""); setNext(""); setConfirm("");
      setNotice({ tone: "success", text: "Password changed." });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not change your password." }),
  });
  const submit = (e: React.FormEvent) => {
    e.preventDefault(); setNotice(null);
    if (next.length < 8) {
      setNotice({ tone: "error", text: "New password must be at least 8 characters." });
      return;
    }
    if (next !== confirm) {
      setNotice({ tone: "error", text: "New password and confirmation do not match." });
      return;
    }
    change.mutate();
  };
  return (
    <form className="space-y-4" onSubmit={submit}>
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      <Field label="Current password">
        <Input type="password" autoComplete="current-password" value={current}
          onChange={(e) => setCurrent(e.target.value)} required />
      </Field>
      <Field label="New password">
        <Input type="password" autoComplete="new-password" value={next}
          onChange={(e) => setNext(e.target.value)} required />
      </Field>
      <Field label="Confirm new password">
        <Input type="password" autoComplete="new-password" value={confirm}
          onChange={(e) => setConfirm(e.target.value)} required />
      </Field>
      <Button type="submit" disabled={change.isPending}>
        <Lock className="h-4 w-4" aria-hidden />
        {change.isPending ? "Changing…" : "Change password"}
      </Button>
    </form>
  );
}

export function ActiveSessions() {
  const qc = useQueryClient();
  const router = useRouter();
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const q = useQuery({
    queryKey: ["auth-sessions"],
    queryFn: () => api<{ items: {
      id: string; user_agent?: string | null; ip_address?: string | null;
      created_at: string; last_used_at?: string | null; expires_at: string;
      current: boolean;
    }[] }>("/auth/sessions"),
    retry: 1,
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api(`/auth/sessions/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setNotice({ tone: "success", text: "Session signed out." });
      void qc.invalidateQueries({ queryKey: ["auth-sessions"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not revoke the session." }),
  });
  const revokeAll = useMutation({
    // Revoke every session, including this one. The backend clears the auth
    // cookies and the old refresh token is rejected on any later replay.
    mutationFn: () => api<{ revoked: number }>("/auth/sessions/revoke-all", {
      method: "POST",
    }),
    onSuccess: (res) => {
      // Revoke-all signs this device out too: clear local tokens and return
      // to the login page instead of leaving a dead session on screen.
      clearTokens();
      router.replace(`/login?signedOut=${res.revoked}`);
      router.refresh();
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not revoke sessions." }),
  });
  const items = q.data?.items ?? [];
  return (
    <SectionCard title="Active sessions"
      subtitle="Every sign-in is a separately revocable session; refresh tokens rotate on use."
      action={
        <Button type="button" variant="outline" disabled={revokeAll.isPending}
          onClick={() => revokeAll.mutate()}>
          <ShieldAlert className="h-4 w-4" aria-hidden />
          {revokeAll.isPending ? "Signing out…" : "Sign out all devices"}
        </Button>
      }>
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      {q.isLoading && <Spinner label="Loading sessions…" />}
      {q.isError && <ErrorState message={(q.error as Error).message}
        onRetry={() => void q.refetch()} />}
      {q.data && items.length === 0 && (
        <EmptyNote>No active sessions are recorded for this account.</EmptyNote>)}
      {items.length > 0 && (
        <ul className="divide-y divide-[#e3eefb]">
          {items.map((s) => (
            <li key={s.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 font-semibold text-[#0a2540]">
                  <ShieldCheck className="h-4 w-4 text-[#0077e6]" aria-hidden />
                  {s.current ? "This device" : "Signed-in device"}
                  {s.current && <span className="rounded-full bg-[#EFF6FF] px-2 py-0.5 text-xs font-semibold text-[#0077e6]">current</span>}
                </p>
                <p className="mt-0.5 break-words text-sm text-[#47617f]">
                  {s.user_agent || "Unknown browser"} · {s.ip_address || "unknown IP"}
                </p>
                <p className="text-xs text-[#5B7290]">
                  Signed in {fmtDateTime(s.created_at)}
                  {s.last_used_at ? ` · last active ${fmtDateTime(s.last_used_at)}` : ""}
                </p>
              </div>
              {!s.current && (
                <Button type="button" variant="outline" disabled={revoke.isPending}
                  onClick={() => revoke.mutate(s.id)}>
                  <Trash2 className="h-4 w-4" aria-hidden /> Sign out
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

export function SettingsInner({ role }: { role: Role }) {
  const { user } = useAuth();
  return (
    <div className="space-y-6">
      <div className="grid items-start gap-6 lg:grid-cols-2">
      <SectionCard title="Account information"
        subtitle="Your sign-in details on SkillBridge AI.">
        <dl className="space-y-3 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="font-semibold text-[#0F2A44]">Name</dt>
            <dd className="text-right text-[#33507a]">{user?.full_name ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="font-semibold text-[#0F2A44]">Email</dt>
            <dd className="break-all text-right text-[#33507a]">{user?.email ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="font-semibold text-[#0F2A44]">Role</dt>
            <dd className="text-[#33507a]">{ROLE_LABEL[role]}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="font-semibold text-[#0F2A44]">Email verified</dt>
            <dd className="text-[#33507a]">{user?.email_verified ? "Yes" : "Not yet"}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="font-semibold text-[#0F2A44]">Timezone</dt>
            <dd className="text-[#33507a]">{user?.timezone ?? "—"}</dd>
          </div>
        </dl>
        <div className="mt-5 flex flex-wrap gap-3">
          <Link href={PROFILE_PATH[role]} className={outlineLinkCls}>
            <User className="h-4 w-4" aria-hidden /> Edit profile
          </Link>
          <Link href="/notifications" className={outlineLinkCls}>
            <Bell className="h-4 w-4" aria-hidden /> Notifications
          </Link>
        </div>
        <p className="mt-4 text-xs text-[#5B7290]">
          Notification preferences are not configurable yet; important account
          updates always appear in Notifications.
        </p>
      </SectionCard>
      <SectionCard title="Change password"
        subtitle="Use a strong password you do not reuse elsewhere.">
        <ChangePasswordForm />
      </SectionCard>
      </div>
      <ActiveSessions />
    </div>
  );
}

/* ---------------- Admin: users + verification ---------------- */

const KIND_LABEL: Record<string, string> = {
  teacher: "Teacher / Expert", psychologist: "Psychologist",
  researcher: "Researcher / Mentor", TEACHER: "Teacher / Expert",
  PSYCHOLOGIST: "Psychologist", RESEARCHER: "Researcher / Mentor",
};

function DetailRows({ data }: { data: Record<string, unknown> }) {
  const skip = new Set(["id", "user_id", "avatar_url", "password_hash"]);
  const rows = Object.entries(data).filter(([k, v]) =>
    !skip.has(k) && v !== null && v !== undefined && v !== "" &&
    !(Array.isArray(v) && v.length === 0));
  if (rows.length === 0) return <EmptyNote>No further details recorded.</EmptyNote>;
  return (
    <dl className="space-y-3 text-sm">
      {rows.map(([k, v]) => (
        <div key={k}>
          <dt className="font-semibold capitalize text-[#0F2A44]">
            {k.replaceAll("_", " ")}</dt>
          <dd className="mt-0.5 whitespace-pre-wrap break-words text-[#33507a]">
            {Array.isArray(v)
              ? v.map((item, i) => (
                  <span key={i} className="block">
                    {typeof item === "object" && item !== null
                      ? Object.entries(item as Record<string, unknown>)
                          .filter(([, x]) => x !== null && x !== undefined && x !== "")
                          .map(([ik, iv]) => `${ik.replaceAll("_", " ")}: ${String(iv)}`)
                          .join(" · ")
                      : String(item)}
                  </span>))
              : typeof v === "object"
                ? Object.entries(v as Record<string, unknown>)
                    .filter(([, x]) => x !== null && x !== undefined && x !== "")
                    .map(([ik, iv]) => `${ik.replaceAll("_", " ")}: ${Array.isArray(iv) ? iv.join(", ") : String(iv)}`)
                    .join("\n")
                : String(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Modal({ title, onClose, children }: {
  title: string; onClose: () => void; children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-6"
      role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" aria-label="Close dialog" onClick={onClose}
        className="absolute inset-0 bg-[#020b2e]/60" />
      <div className="relative max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-t-3xl bg-white p-6 shadow-2xl sm:rounded-3xl">
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-lg font-extrabold text-[#0F2A44]">{title}</h2>
          <button type="button" aria-label="Close" onClick={onClose}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#F5F9FF] text-[#0B5ED7]">
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function AdminUsersManager({ presetRole, title }: {
  presetRole?: Role; title: string;
}) {
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [role, setRole] = useState<string>(presetRole ?? "");
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [viewId, setViewId] = useState<string | null>(null);
  const params = new URLSearchParams({ page_size: "50" });
  if (q.trim()) params.set("q", q.trim());
  if (role) params.set("role", role);
  const users = useQuery({
    queryKey: ["admin", "users", q, role],
    queryFn: () => api<{ items: ApiUser[]; total: number }>(`/admin/users?${params}`),
  });
  const detail = useQuery({
    queryKey: ["admin", "user-detail", viewId],
    queryFn: () => api<Record<string, unknown>>(`/phase02/admin/users/${viewId}`),
    enabled: !!viewId,
    retry: 1,
  });
  const setStatus = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      api(`/admin/users/${id}/status`, {
        method: "POST", body: JSON.stringify({ decision }),
      }),
    onSuccess: () => {
      setNotice({ tone: "success", text: "Account status updated and audit-logged." });
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Update failed." }),
  });
  return (
    <>
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      <SectionCard title={title}
        subtitle={users.data ? `${users.data.total} accounts` : undefined}>
        <div className={`mb-4 grid gap-3 ${presetRole ? "" : "sm:grid-cols-[1fr_220px]"}`}>
          <Input placeholder="Search by name or email" value={q}
            onChange={(e) => setQ(e.target.value)} aria-label="Search users" />
          {!presetRole && (
            <Select value={role} onChange={(e) => setRole(e.target.value)}
              aria-label="Filter by role">
              <option value="">All roles</option>
              <option value="STUDENT">Students</option>
              <option value="TEACHER">Teachers / Experts</option>
              <option value="RESEARCHER">Researchers / Mentors</option>
              <option value="PSYCHOLOGIST">Psychologists</option>
              <option value="ADMIN">Administrators</option>
            </Select>
          )}
        </div>
        {users.isLoading && <Spinner label="Loading users…" />}
        {users.isError && (
          <ErrorState message={(users.error as Error).message}
            onRetry={() => void users.refetch()} />)}
        {users.data && users.data.items.length === 0 && (
          <EmptyNote>No users match this search.</EmptyNote>)}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead>
              <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
                <th className="py-2 pr-3 font-semibold">User</th>
                <th className="py-2 pr-3 font-semibold">Role</th>
                <th className="py-2 pr-3 font-semibold">Status</th>
                <th className="py-2 font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EFF6FF]">
              {(users.data?.items ?? []).map((u) => (
                <tr key={u.id}>
                  <td className="py-3 pr-3">
                    <span className="flex items-center gap-2.5">
                      {avatarSrc(u.avatar_url) ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={avatarSrc(u.avatar_url) ?? ""} alt="" width={36} height={36}
                          className="h-9 w-9 shrink-0 rounded-full object-cover" />
                      ) : (
                        <span aria-hidden className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#0B5ED7] text-xs font-bold text-white">
                          {u.full_name.split(" ").filter(Boolean).slice(0, 2)
                            .map((w) => w[0]).join("").toUpperCase()}
                        </span>
                      )}
                      <span className="min-w-0">
                        <span className="block truncate font-bold text-[#0a2540]">{u.full_name}</span>
                        <span className="block truncate text-xs text-[#47617f]">{u.email}</span>
                      </span>
                    </span>
                  </td>
                  <td className="py-3 pr-3 text-[#33507a]">{ROLE_LABEL[u.role] ?? u.role}</td>
                  <td className="py-3 pr-3"><StatusBadge status={u.status} /></td>
                  <td className="py-3">
                    <span className="flex flex-wrap gap-2">
                      <Button type="button" variant="outline" onClick={() => setViewId(u.id)}>
                        <Eye className="h-4 w-4" aria-hidden /> View
                      </Button>
                      {u.role !== "ADMIN" && (u.status === "ACTIVE" ? (
                        <Button type="button" variant="danger" disabled={setStatus.isPending}
                          onClick={() => setStatus.mutate({ id: u.id, decision: "suspend" })}>
                          Suspend</Button>
                      ) : (
                        <Button type="button" disabled={setStatus.isPending}
                          onClick={() => setStatus.mutate({ id: u.id, decision: "activate" })}>
                          Activate</Button>
                      ))}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>
      {viewId && (
        <Modal title="User profile" onClose={() => setViewId(null)}>
          {detail.isLoading && <Spinner label="Loading profile…" />}
          {detail.isError && (
            <ErrorState message={(detail.error as Error).message}
              onRetry={() => void detail.refetch()} />)}
          {detail.data && <DetailRows data={detail.data} />}
        </Modal>
      )}
    </>
  );
}

export function VerificationManager({ initialItems }: {
  initialItems?: VerificationRequest[];
}) {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [filter, setFilter] = useState<"pending" | "all">("pending");
  const [view, setView] = useState<VerificationRequest | null>(null);
  const [rejecting, setRejecting] = useState<VerificationRequest | null>(null);
  const [reason, setReason] = useState("");
  const q = useQuery({
    queryKey: ["admin", "verification-requests"],
    queryFn: () => api<{ items: VerificationRequest[] }>("/admin/verification-requests"),
    enabled: !initialItems,
    retry: 1,
  });
  const detail = useQuery({
    queryKey: ["admin", "verification-detail", view?.kind, view?.id],
    queryFn: () => api<Record<string, unknown>>(
      `/phase02/admin/verification/${view!.kind}/${view!.id}`),
    enabled: !!view,
    retry: 1,
  });
  const decide = useMutation({
    mutationFn: ({ kind, id, decision, note }: {
      kind: string; id: string; decision: "approve" | "reject"; note?: string;
    }) => api(`/admin/verification/${kind}/${id}`, {
      method: "POST", body: JSON.stringify({ decision, note }),
    }),
    onSuccess: (_r, vars) => {
      setNotice({ tone: "success", text: vars.decision === "approve"
        ? "Profile approved and verified. The user has been notified."
        : "Profile rejected with your reason. The user has been notified." });
      setRejecting(null); setReason(""); setView(null);
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
      void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Decision failed." }),
  });
  const all = initialItems ?? q.data?.items ?? [];
  const items = all.filter((i) =>
    filter === "all" || ["PENDING", "UNDER_REVIEW"].includes(i.verification_status));

  const actions = (item: VerificationRequest) => (
    <span className="flex flex-wrap gap-2">
      <Button type="button" variant="outline" onClick={() => setView(item)}>
        <Eye className="h-4 w-4" aria-hidden /> View details
      </Button>
      {item.verification_status !== "VERIFIED" && (
        <button type="button" disabled={decide.isPending}
          onClick={() => decide.mutate({ kind: item.kind, id: item.id, decision: "approve" })}
          className="inline-flex items-center justify-center gap-2 rounded-full bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50">
          <Check className="h-4 w-4" aria-hidden /> Approve
        </button>
      )}
      {item.verification_status !== "REJECTED" && item.verification_status !== "VERIFIED" && (
        <button type="button" disabled={decide.isPending}
          onClick={() => { setRejecting(item); setReason(""); }}
          className="inline-flex items-center justify-center gap-2 rounded-full bg-pink-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-pink-700 disabled:opacity-50">
          <X className="h-4 w-4" aria-hidden /> Reject
        </button>
      )}
    </span>
  );

  return (
    <>
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      <SectionCard title="Verification requests"
        subtitle="Pending requests first. Verified profiles become publicly bookable / listed. Every decision is audit-logged."
        action={initialItems ? undefined : (
          <div className="flex gap-2" role="group" aria-label="Filter verification requests">
            {(["pending", "all"] as const).map((f) => (
              <button key={f} type="button" onClick={() => setFilter(f)}
                aria-pressed={filter === f}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  filter === f
                    ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white shadow-[0_6px_18px_rgba(0,144,255,0.4)]"
                    : "border border-[#c9def7] bg-white text-[#0077e6] hover:bg-[#eff8ff]"}`}>
                {f === "pending" ? "Pending" : "All"}
              </button>
            ))}
          </div>
        )}>
        {!initialItems && q.isLoading && <Spinner label="Loading verification requests…" />}
        {!initialItems && q.isError && (
          <ErrorState message={(q.error as Error).message}
            onRetry={() => void q.refetch()} />)}
        {(initialItems || q.data) && items.length === 0 && (
          <EmptyNote>
            {filter === "pending"
              ? "No pending verification requests. New teacher, psychologist and researcher sign-ups will appear here."
              : "No professional profiles yet."}
          </EmptyNote>
        )}
        <ul className="space-y-3">
          {items.map((item) => (
            <li key={`${item.kind}-${item.id}`}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 font-bold text-[#0a2540]">
                  {item.full_name ?? "Unnamed user"}
                  <span className="rounded-full bg-[#eff6ff] px-2.5 py-0.5 text-xs font-semibold text-[#0077e6]">
                    {KIND_LABEL[item.kind] ?? item.kind}
                  </span>
                  <VerificationPill status={item.verification_status} />
                </p>
                <p className="mt-0.5 break-words text-sm text-[#47617f]">
                  {item.email}{item.detail ? ` · ${item.detail}` : ""} · {fmtDate(item.created_at)}
                </p>
              </div>
              {actions(item)}
            </li>
          ))}
        </ul>
      </SectionCard>

      {view && (
        <Modal title={`${view.full_name ?? "Applicant"} — ${KIND_LABEL[view.kind] ?? view.kind}`}
          onClose={() => setView(null)}>
          {detail.isLoading && <Spinner label="Loading application details…" />}
          {detail.isError && (
            <ErrorState message={(detail.error as Error).message}
              onRetry={() => void detail.refetch()} />)}
          {detail.data && <DetailRows data={detail.data} />}
          <div className="mt-6 border-t border-[#EFF6FF] pt-4">{actions(view)}</div>
        </Modal>
      )}

      {rejecting && (
        <Modal title={`Reject ${rejecting.full_name ?? "this profile"}?`}
          onClose={() => setRejecting(null)}>
          <p className="text-sm text-[#33507a]">
            A reason is required. It is shown to the applicant so they can fix
            their profile and be reviewed again.
          </p>
          <div className="mt-4">
            <Field label="Rejection reason (required)">
              <Textarea rows={4} value={reason} autoFocus
                placeholder="e.g. License number could not be verified. Please upload a clear copy."
                onChange={(e) => setReason(e.target.value)} />
            </Field>
          </div>
          <div className="mt-5 flex flex-wrap gap-3">
            <button type="button"
              disabled={decide.isPending || reason.trim().length < 3}
              onClick={() => decide.mutate({
                kind: rejecting.kind, id: rejecting.id,
                decision: "reject", note: reason.trim(),
              })}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-pink-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-pink-700 disabled:cursor-not-allowed disabled:opacity-50">
              <X className="h-4 w-4" aria-hidden />
              {decide.isPending ? "Rejecting…" : "Reject with reason"}
            </button>
            <Button type="button" variant="outline" onClick={() => setRejecting(null)}>
              Cancel
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}

/* ---------------- Researcher mentorship (existing API) ---------------- */

interface MentorshipRequest {
  id: string; student_name?: string | null; topic: string;
  message?: string | null; status: string; created_at: string;
}

export function MentorshipRequests() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const q = useQuery({
    queryKey: ["researcher-dashboard"],
    queryFn: () => api<{ mentorship_requests: MentorshipRequest[] }>(
      "/researcher/me/dashboard"),
    retry: 1,
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "accept" | "decline" }) =>
      api(`/researcher/me/mentorship-requests/${id}/decision`, {
        method: "POST", body: JSON.stringify({ decision }),
      }),
    onSuccess: (_r, vars) => {
      setNotice({ tone: "success", text: vars.decision === "accept"
        ? "Mentorship request accepted. The student has been notified."
        : "Mentorship request declined. The student has been notified." });
      void queryClient.invalidateQueries({ queryKey: ["researcher-dashboard"] });
      void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Decision failed." }),
  });
  const items = q.data?.mentorship_requests ?? [];
  return (
    <div className="space-y-4">
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      {q.isLoading && <Spinner label="Loading mentorship requests…" />}
      {q.isError && (
        <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />)}
      {q.data && items.length === 0 && (
        <EmptyNote>
          No mentorship requests yet. Once your profile is verified, students
          can find you and request guidance here.
        </EmptyNote>
      )}
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id}
            className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
            <div className="min-w-0 max-w-2xl">
              <p className="font-bold text-[#0a2540]">{r.topic}</p>
              <p className="text-sm text-[#47617f]">
                From {r.student_name ?? "a student"} · {fmtDate(r.created_at)}
              </p>
              {r.message && <p className="mt-1 text-sm text-[#33507a]">{r.message}</p>}
            </div>
            <div className="flex items-center gap-2">
              <StatusBadge status={r.status} />
              {r.status === "PENDING" && (
                <>
                  <button type="button" disabled={decide.isPending}
                    onClick={() => decide.mutate({ id: r.id, decision: "accept" })}
                    className="inline-flex items-center gap-1.5 rounded-full bg-emerald-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50">
                    <Check className="h-4 w-4" aria-hidden /> Accept
                  </button>
                  <button type="button" disabled={decide.isPending}
                    onClick={() => decide.mutate({ id: r.id, decision: "decline" })}
                    className="inline-flex items-center gap-1.5 rounded-full bg-pink-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-pink-700 disabled:opacity-50">
                    <X className="h-4 w-4" aria-hidden /> Decline
                  </button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export { primaryLinkCls };
