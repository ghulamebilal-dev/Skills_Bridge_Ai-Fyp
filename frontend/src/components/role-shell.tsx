"use client";
/** Phase 02 role shell: deep-navy sidebar (logo, icon nav, active blue pill,
 * Logout at bottom), white/light-blue main, topbar with live search,
 * notifications bell dropdown and avatar/name/role dropdown. Mobile gets a
 * hamburger drawer. All data is real API data; nothing is hardcoded. */
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Atom, Award, BarChart3, Bell, BookOpen, Bot, CalendarCheck, CalendarClock,
  ChevronDown, ClipboardCheck, Compass, FileText, FlaskConical, FolderOpen,
  Gift, GraduationCap, HeartHandshake, LayoutDashboard, LifeBuoy, LogOut,
  Mail, Menu, MessageSquare, PlusCircle, Route, ScrollText, Search, Settings,
  ShieldCheck, Sparkles, Target, TrendingUp, Trophy, User, Users, Video,
  Wallet, Webhook, X,
  type LucideIcon,
} from "lucide-react";
import { api, type User as ApiUser } from "@/lib/api";
import { RequireRole, useAuth } from "@/lib/auth";
import { CalmBanner } from "@/components/blueprint";
import {
  avatarSrc, fmtDateTime, PROFILE_PATH, SETTINGS_PATH,
  type NotificationItem, type SearchItem,
} from "@/lib/phase02";

export type Role = ApiUser["role"];

export interface RoleNavItem { href: string; label: string; icon: LucideIcon; group?: string }

export const STUDENT_NAV: RoleNavItem[] = [
  { href: "/student", label: "Dashboard", icon: LayoutDashboard, group: "Learn" },
  { href: "/student/lms", label: "Learning Home", icon: GraduationCap, group: "Learn" },
  { href: "/student/lms/my-courses", label: "My Courses", icon: BookOpen, group: "Learn" },
  { href: "/student/assistant", label: "AI Assistant", icon: Bot, group: "Learn" },
  { href: "/student/lms/catalog", label: "Explore Courses", icon: Compass, group: "Learn" },
  { href: "/student/lms/live-classes", label: "Live Classes", icon: Video, group: "Learn" },
  { href: "/student/lms/assignments", label: "Assignments", icon: FileText, group: "Learn" },
  { href: "/student/lms/quizzes", label: "Quizzes", icon: ClipboardCheck, group: "Learn" },
  { href: "/student/lms/certificates", label: "Certificates", icon: Award, group: "Learn" },
  { href: "/student/lms/discussions", label: "Discussions", icon: MessageSquare, group: "Learn" },
  { href: "/student/lms/progress", label: "Progress", icon: TrendingUp, group: "Learn" },
  { href: "/student/recommendations", label: "Recommendations", icon: Sparkles, group: "Grow" },
  { href: "/student/learning-path", label: "Learning Path", icon: Route, group: "Grow" },
  { href: "/student/assessments", label: "My Assessments", icon: ClipboardCheck, group: "Grow" },
  { href: "/student/achievements", label: "Achievements", icon: Trophy, group: "Grow" },
  { href: "/student/challenges", label: "Challenges", icon: Target, group: "Grow" },
  { href: "/student/leaderboard", label: "Leaderboard", icon: BarChart3, group: "Grow" },
  { href: "/student/rewards", label: "Rewards", icon: Gift, group: "Grow" },
  { href: "/student/profile", label: "Profile", icon: User, group: "Account" },
  { href: "/student/support", label: "Help & Support", icon: LifeBuoy, group: "Account" },
  { href: "/student/settings", label: "Settings", icon: Settings, group: "Account" },
];

export const TEACHER_NAV: RoleNavItem[] = [
  { href: "/expert", label: "Dashboard", icon: LayoutDashboard, group: "Teach" },
  { href: "/expert/lms", label: "My Courses", icon: BookOpen, group: "Teach" },
  { href: "/expert/lms/courses/new", label: "Create Course", icon: PlusCircle, group: "Teach" },
  { href: "/expert/lms/live-classes", label: "Live Classes", icon: Video, group: "Teach" },
  { href: "/expert/lms/assignments", label: "Assignments", icon: FileText, group: "Teach" },
  { href: "/expert/lms/quizzes", label: "Quizzes", icon: ClipboardCheck, group: "Teach" },
  { href: "/expert/ai-assistant", label: "AI Assistant", icon: Bot, group: "Teach" },
  { href: "/expert/students", label: "Students", icon: Users, group: "Teach" },
  { href: "/expert/earnings", label: "Earnings", icon: Wallet, group: "Workspace" },
  { href: "/expert/availability", label: "Availability", icon: CalendarClock, group: "Workspace" },
  { href: "/expert/profile", label: "My Profile", icon: User, group: "Workspace" },
  { href: "/notifications", label: "Notifications", icon: Bell, group: "Workspace" },
  { href: "/expert/settings", label: "Settings", icon: Settings, group: "Workspace" },
];

export const RESEARCHER_NAV: RoleNavItem[] = [
  { href: "/researcher", label: "Dashboard", icon: LayoutDashboard },
  { href: "/researcher/profile", label: "My Profile", icon: User },
  { href: "/researcher/publications", label: "Publications", icon: FileText },
  { href: "/researcher/interests", label: "Research Interests", icon: Atom },
  { href: "/researcher/mentorship", label: "Mentorship", icon: Users },
  { href: "/researcher/resources", label: "Research Resources", icon: FolderOpen },
  { href: "/researcher/availability", label: "Availability", icon: CalendarClock },
  { href: "/notifications", label: "Notifications", icon: Bell },
  { href: "/researcher/settings", label: "Settings", icon: Settings },
];

export const PSYCHOLOGIST_NAV: RoleNavItem[] = [
  { href: "/psychologist", label: "Dashboard", icon: LayoutDashboard },
  { href: "/psychologist/profile", label: "My Profile", icon: User },
  { href: "/psychologist/appointments", label: "Consultations", icon: CalendarCheck },
  { href: "/psychologist/availability", label: "Availability", icon: CalendarClock },
  { href: "/psychologist/credentials", label: "Professional Credentials", icon: ShieldCheck },
  { href: "/psychologist/resources", label: "Resources", icon: BookOpen },
  { href: "/notifications", label: "Notifications", icon: Bell },
  { href: "/psychologist/settings", label: "Settings", icon: Settings },
];

export const ADMIN_NAV: RoleNavItem[] = [
  { href: "/admin", label: "Dashboard", icon: LayoutDashboard },
  { href: "/admin/users", label: "User Management", icon: Users },
  { href: "/admin/students", label: "Student Management", icon: GraduationCap },
  { href: "/admin/teachers", label: "Teacher Management", icon: BookOpen },
  { href: "/admin/mentors", label: "Mentor Management", icon: FlaskConical },
  { href: "/admin/psychologists", label: "Psychologist Management", icon: HeartHandshake },
  { href: "/admin/verification", label: "Verification Requests", icon: ShieldCheck },
  { href: "/admin/content", label: "Content Management", icon: FileText },
  { href: "/admin/lms", label: "LMS Management", icon: GraduationCap },
  { href: "/admin/gamification", label: "Gamification", icon: Trophy },
  { href: "/admin/payments", label: "Payments & Refunds", icon: Wallet },
  { href: "/admin/emails", label: "Email Deliveries", icon: Mail },
  { href: "/admin/webhooks", label: "Webhook Events", icon: Webhook },
  { href: "/admin/ai", label: "AI Assistant", icon: Bot },
  { href: "/admin/settings", label: "System Settings", icon: Settings },
  { href: "/admin/audit-logs", label: "Audit Logs", icon: ScrollText },
];

export const ROLE_NAV: Record<Role, RoleNavItem[]> = {
  STUDENT: STUDENT_NAV, TEACHER: TEACHER_NAV, PSYCHOLOGIST: PSYCHOLOGIST_NAV,
  RESEARCHER: RESEARCHER_NAV, ADMIN: ADMIN_NAV,
};

export const ROLE_LABEL: Record<Role, string> = {
  STUDENT: "Student", TEACHER: "Teacher / Expert",
  PSYCHOLOGIST: "Psychologist", RESEARCHER: "Researcher / Mentor",
  ADMIN: "Administrator",
};

/* ------------------------------------------------------------------ */
/* Shared building blocks                                              */
/* ------------------------------------------------------------------ */

export function StatCard({ label, value, sub, icon: Icon, href, tone = "blue" }: {
  label: string; value: string; sub?: string; icon: LucideIcon;
  href?: string; tone?: "blue" | "amber" | "green";
}) {
  const chip = tone === "amber"
    ? "from-amber-100 to-amber-50 text-amber-700"
    : tone === "green"
      ? "from-emerald-100 to-emerald-50 text-emerald-700"
      : "from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]";
  const body = (
    <>
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br ${chip}`}>
        <Icon className="h-5 w-5" aria-hidden />
      </span>
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium text-[#5B7290]">{label}</span>
        <span className="block truncate text-2xl font-extrabold leading-tight text-[#0F2A44]">{value}</span>
        {sub && <span className="block truncate text-xs text-[#5B7290]">{sub}</span>}
      </span>
    </>
  );
  const cls = "sb-card flex min-w-0 items-center gap-3 p-4";
  return href
    ? <Link href={href} className={`${cls} sb-card-hover`}>{body}</Link>
    : <div className={cls}>{body}</div>;
}

export function SectionCard({ id, title, subtitle, action, children, className = "" }: {
  id?: string; title: string; subtitle?: string; action?: React.ReactNode;
  children: React.ReactNode; className?: string;
}) {
  return (
    <section id={id} aria-label={title}
      className={`sb-card min-w-0 scroll-mt-24 p-5 sm:p-6 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-bold text-[#0F2A44]">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-[#5B7290]">{subtitle}</p>}
        </div>
        {action}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

export function ProgressBar({ percent, label }: { percent: number; label?: string }) {
  const pct = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  return (
    <div>
      {label && (
        <p className="mb-1 flex justify-between text-xs font-medium text-[#5B7290]">
          <span>{label}</span><span>{Math.round(pct)}%</span>
        </p>
      )}
      <div className="h-2.5 overflow-hidden rounded-full bg-[#EFF6FF]" role="progressbar"
        aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}
        aria-label={label ?? "Progress"}>
        <div className="h-full rounded-full bg-gradient-to-r from-[#0077ff] to-[#00c2ff] transition-all motion-reduce:transition-none"
          style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function EmptyNote({ children }: { children: React.ReactNode }) {
  return (
    <p className="rounded-xl border border-dashed border-[#DCE8F7] bg-[#F5F9FF] p-4 text-sm text-[#5B7290]">
      {children}
    </p>
  );
}

export const primaryLinkCls =
  "sb-btn-primary inline-flex items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold text-white";
export const outlineLinkCls =
  "inline-flex items-center justify-center gap-2 rounded-full border-[1.5px] border-[#00c2ff]/70 bg-white px-5 py-2.5 text-sm font-semibold text-[#0077e6] transition hover:bg-[#eff8ff] hover:shadow-[0_0_16px_rgba(0,194,255,0.35)]";

/* ------------------------------------------------------------------ */
/* Topbar widgets                                                      */
/* ------------------------------------------------------------------ */

function useOutsideClose(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) close();
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, close]);
  return ref;
}

function SearchBox() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);
  const results = useQuery({
    queryKey: ["phase02-search", debounced],
    queryFn: () => api<{ items: SearchItem[] }>(
      `/phase02/search?q=${encodeURIComponent(debounced)}`),
    enabled: debounced.length >= 2,
    retry: 1,
  });
  const ref = useOutsideClose(open, () => setOpen(false));
  const items = results.data?.items ?? [];
  const go = (href: string) => { setOpen(false); setQ(""); router.push(href); };
  return (
    <div ref={ref} className="relative min-w-0 flex-1 sm:max-w-md">
      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4.5 w-4.5 -translate-y-1/2 text-[#5B7290]" aria-hidden />
      <input
        type="search" value={q} aria-label="Search SkillBridge"
        placeholder="Search courses, people, pages…"
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "Enter" && items[0]) go(items[0].href);
        }}
        className="w-full rounded-full border border-[#DCE8F7] bg-[#F5F9FF] py-2.5 pl-10 pr-4 text-sm text-[#0F2A44] transition placeholder:text-[#5B7290] focus:border-[#00c2ff] focus:bg-white focus:outline-none focus:ring-4 focus:ring-cyan-400/20" />
      {open && debounced.length >= 2 && (
        <div className="absolute left-0 right-0 top-full z-40 mt-2 overflow-hidden rounded-2xl border border-[#DCE8F7] bg-white shadow-[0_18px_40px_rgba(4,42,110,0.18)]"
          role="listbox" aria-label="Search results">
          {results.isLoading && <p className="px-4 py-3 text-sm text-[#5B7290]">Searching…</p>}
          {results.isError && (
            <p className="px-4 py-3 text-sm text-red-700">
              Search is unavailable right now.</p>)}
          {results.data && items.length === 0 && (
            <p className="px-4 py-3 text-sm text-[#5B7290]">
              No results for “{debounced}”.</p>)}
          <ul className="max-h-80 overflow-y-auto">
            {items.map((item, i) => (
              <li key={`${item.href}-${i}`}>
                <button type="button" role="option" aria-selected={false}
                  onClick={() => go(item.href)}
                  className="flex w-full items-start justify-between gap-3 px-4 py-3 text-left transition hover:bg-[#F5F9FF]">
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-semibold text-[#0F2A44]">{item.title}</span>
                    {item.subtitle && (
                      <span className="block truncate text-xs text-[#5B7290]">{item.subtitle}</span>)}
                  </span>
                  {item.kind && (
                    <span className="shrink-0 rounded-full bg-[#EFF6FF] px-2 py-0.5 text-[11px] font-semibold text-[#0077e6]">
                      {item.kind}</span>)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function BellMenu() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const notes = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<{ items: NotificationItem[]; unread: number }>(
      "/notifications?page_size=8"),
    retry: 1,
  });
  const unread = notes.data?.unread ?? 0;
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    void queryClient.invalidateQueries({ queryKey: ["notifications-page"] });
    void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
  };
  const markRead = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: invalidate,
  });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: invalidate,
  });
  const ref = useOutsideClose(open, () => setOpen(false));
  const items = notes.data?.items ?? [];
  return (
    <div ref={ref} className="relative shrink-0">
      <button type="button" onClick={() => setOpen((v) => !v)}
        aria-haspopup="true" aria-expanded={open}
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : "Notifications"}
        className="relative flex h-10 w-10 items-center justify-center rounded-full border border-[#DCE8F7] bg-[#F5F9FF] text-[#0B5ED7] transition hover:bg-[#EFF6FF]">
        <Bell className="h-5 w-5" aria-hidden />
        {unread > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-[#2563EB] px-1 text-[11px] font-bold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-full z-40 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-[#DCE8F7] bg-white shadow-[0_18px_40px_rgba(4,42,110,0.18)]"
          role="menu" aria-label="Notifications preview">
          <div className="flex items-center justify-between border-b border-[#EFF6FF] px-4 py-3">
            <p className="text-sm font-bold text-[#0F2A44]">Notifications</p>
            {unread > 0 && (
              <button type="button" disabled={markAll.isPending}
                onClick={() => markAll.mutate()}
                className="text-xs font-semibold text-[#0077e6] hover:underline">
                Mark all read</button>)}
          </div>
          {notes.isLoading && <p className="px-4 py-3 text-sm text-[#5B7290]">Loading…</p>}
          {notes.isError && (
            <p className="px-4 py-3 text-sm text-red-700">Could not load notifications.</p>)}
          {notes.data && items.length === 0 && (
            <p className="px-4 py-3 text-sm text-[#5B7290]">No notifications yet.</p>)}
          <ul className="max-h-80 overflow-y-auto">
            {items.map((n) => (
              <li key={n.id}
                className={`border-b border-[#F5F9FF] px-4 py-3 ${n.is_read ? "" : "bg-[#F5F9FF]"}`}>
                <p className="text-sm font-semibold text-[#0F2A44]">{n.title}</p>
                {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-[#5B7290]">{n.body}</p>}
                <p className="mt-1 flex items-center gap-3 text-[11px] text-[#5B7290]">
                  <span>{fmtDateTime(n.created_at)}</span>
                  {n.link && (
                    <Link href={n.link} onClick={() => setOpen(false)}
                      className="font-semibold text-[#0077e6] hover:underline">Open</Link>)}
                  {!n.is_read && (
                    <button type="button" disabled={markRead.isPending}
                      onClick={() => markRead.mutate(n.id)}
                      className="font-semibold text-[#0077e6] hover:underline">
                      Mark read</button>)}
                </p>
              </li>
            ))}
          </ul>
          <Link href="/notifications" onClick={() => setOpen(false)}
            className="block px-4 py-3 text-center text-sm font-semibold text-[#0077e6] transition hover:bg-[#F5F9FF]">
            View All
          </Link>
        </div>
      )}
    </div>
  );
}

function AvatarMenu({ role }: { role: Role }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useOutsideClose(open, () => setOpen(false));
  if (!user) return null;
  const initials = user.full_name.split(" ").filter(Boolean)
    .slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
  const src = avatarSrc(user.avatar_url);
  return (
    <div ref={ref} className="relative shrink-0">
      <button type="button" onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu" aria-expanded={open}
        className="flex items-center gap-2.5 rounded-full py-1 pl-1 pr-2 transition hover:bg-[#F5F9FF]">
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src} alt="" width={40} height={40}
            className="h-10 w-10 rounded-full object-cover" />
        ) : (
          <span aria-hidden className="flex h-10 w-10 items-center justify-center rounded-full bg-[#0B5ED7] text-sm font-bold text-white">
            {initials}
          </span>
        )}
        <span className="hidden text-left sm:block">
          <span className="block max-w-40 truncate text-sm font-semibold leading-tight text-[#0F2A44]">
            {user.full_name}
          </span>
          <span className="block text-xs text-[#5B7290]">{ROLE_LABEL[user.role]}</span>
        </span>
        <ChevronDown className="h-4 w-4 text-[#5B7290]" aria-hidden />
      </button>
      {open && (
        <div role="menu" aria-label="Account menu"
          className="absolute right-0 top-full z-40 mt-2 w-56 overflow-hidden rounded-2xl border border-[#DCE8F7] bg-white py-1.5 shadow-[0_18px_40px_rgba(4,42,110,0.18)]">
          <p className="truncate px-4 py-2 text-xs text-[#5B7290]">{user.email}</p>
          <Link href={PROFILE_PATH[role]} role="menuitem" onClick={() => setOpen(false)}
            className="flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium text-[#0F2A44] transition hover:bg-[#F5F9FF]">
            <User className="h-4 w-4 text-[#0077e6]" aria-hidden /> My Profile
          </Link>
          <Link href={SETTINGS_PATH[role]} role="menuitem" onClick={() => setOpen(false)}
            className="flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium text-[#0F2A44] transition hover:bg-[#F5F9FF]">
            <Settings className="h-4 w-4 text-[#0077e6]" aria-hidden /> Settings
          </Link>
          <button type="button" role="menuitem" onClick={() => void logout()}
            className="flex w-full items-center gap-2.5 px-4 py-2.5 text-left text-sm font-medium text-red-700 transition hover:bg-red-50">
            <LogOut className="h-4 w-4" aria-hidden /> Logout
          </button>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Shell                                                               */
/* ------------------------------------------------------------------ */

function isActive(href: string, pathname: string): boolean {
  const path = href.split("#")[0].split("?")[0];
  if (pathname === path) return true;
  const exactOnly = ["/student", "/expert", "/psychologist", "/researcher",
    "/admin", "/expert/courses", "/admin/users", "/student/lms", "/expert/lms", "/admin/lms"];
  return !exactOnly.includes(path) && pathname.startsWith(`${path}/`);
}

function ShellInner({ role, title, subtitle, nav, children }: {
  role: Role; title: string; subtitle?: string;
  nav: RoleNavItem[]; children: React.ReactNode;
}) {
  const { logout } = useAuth();
  const pathname = usePathname() ?? "";
  const [drawer, setDrawer] = useState(false);
  useEffect(() => {
    if (!drawer) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setDrawer(false); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawer]);

  const navLink = (item: RoleNavItem) => {
    const active = isActive(item.href, pathname);
    const Icon = item.icon;
    return (
      <Link key={`${item.label}-${item.href}`} href={item.href}
        onClick={() => setDrawer(false)}
        aria-current={active ? "page" : undefined}
        className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition motion-reduce:transition-none ${
          active
            ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white shadow-[0_6px_18px_rgba(0,144,255,0.45)]"
            : "text-[#DCE8F7] hover:bg-white/10 hover:text-white"}`}>
        <Icon className="h-4.5 w-4.5 shrink-0" aria-hidden />
        <span className="truncate">{item.label}</span>
      </Link>
    );
  };

  const logo = (
    <Link href="/" className="flex min-w-0 items-center gap-3">
      <GraduationCap className="h-9 w-9 shrink-0 text-[#00c2ff] drop-shadow-[0_0_8px_rgba(0,194,255,0.8)]" aria-hidden />
      <span className="min-w-0">
        <span className="block truncate text-lg font-extrabold leading-tight text-white">
          SkillBridge <span className="text-[#00c2ff]">AI</span>
        </span>
        <span className="block text-[11px] font-medium tracking-wide text-blue-100/70">
          Learn smarter · Grow faster
        </span>
      </span>
    </Link>
  );

  const sidebarBody = (
    <>
      {logo}
      <p className="mt-6 px-3 text-[11px] font-bold uppercase tracking-widest text-[#38BDF8]">
        {ROLE_LABEL[role]} dashboard
      </p>
      <nav className="mt-2 flex-1 space-y-1 overflow-y-auto pr-1"
        aria-label={`${ROLE_LABEL[role]} navigation`}>
        {nav.map((item, i) => (
          <span key={`${item.label}-${item.href}`} className="block">
            {item.group && item.group !== nav[i - 1]?.group && (
              <span className="block px-3 pb-1 pt-4 text-[11px] font-bold uppercase tracking-widest text-[#38BDF8]">
                {item.group}
              </span>
            )}
            {navLink(item)}
          </span>
        ))}
      </nav>
      {role === "STUDENT" && (
        <Link href="/student/achievements" onClick={() => setDrawer(false)}
          className="mt-4 flex items-center gap-3 rounded-2xl border border-cyan-400/25 bg-white/5 px-3.5 py-3 transition hover:bg-white/10">
          <Trophy className="h-7 w-7 shrink-0 text-[#00c2ff] drop-shadow-[0_0_8px_rgba(0,194,255,0.8)]" aria-hidden />
          <span className="min-w-0">
            <span className="block truncate text-sm font-bold text-white">
              Learn More, Achieve More</span>
            <span className="block truncate text-xs text-blue-100/70">
              Earn XP, badges and rewards</span>
          </span>
        </Link>
      )}
      <button type="button" onClick={() => void logout()}
        className="mt-3 flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-[#DCE8F7] transition hover:bg-white/10 hover:text-white">
        <LogOut className="h-4.5 w-4.5" aria-hidden /> Logout
      </button>
    </>
  );

  return (
    <section className="bg-gradient-to-b from-[#f4f9ff] to-[#e8f3ff] text-[#0a2540]">
      <div className="mx-auto flex w-full max-w-[1600px] items-stretch">
        <aside className="sb-navy-bg sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-cyan-400/10 px-4 py-6 lg:flex"
          aria-label={`${ROLE_LABEL[role]} navigation`}>
          {sidebarBody}
        </aside>

        {drawer && (
          <div className="fixed inset-0 z-50 lg:hidden">
            <button type="button" aria-label="Close navigation"
              onClick={() => setDrawer(false)}
              className="absolute inset-0 bg-[#020b2e]/60" />
            <aside className="sb-navy-bg absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col px-4 py-6 shadow-2xl"
              aria-label={`${ROLE_LABEL[role]} navigation`}>
              <button type="button" aria-label="Close menu"
                onClick={() => setDrawer(false)}
                className="absolute right-3 top-3 flex h-9 w-9 items-center justify-center rounded-full bg-white/10 text-white">
                <X className="h-5 w-5" aria-hidden />
              </button>
              {sidebarBody}
            </aside>
          </div>
        )}

        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-30 border-b border-[#DCE8F7] bg-white px-4 py-3 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button type="button" onClick={() => setDrawer(true)}
                aria-label="Open navigation menu" aria-expanded={drawer}
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-[#DCE8F7] bg-[#F5F9FF] text-[#0B5ED7] lg:hidden">
                <Menu className="h-5 w-5" aria-hidden />
              </button>
              <div className="min-w-0 shrink">
                <h1 className="truncate text-lg font-extrabold text-[#0F2A44] sm:text-xl">{title}</h1>
                {subtitle && <p className="hidden truncate text-xs text-[#5B7290] md:block">{subtitle}</p>}
              </div>
              <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-2 sm:gap-3">
                <SearchBox />
                <BellMenu />
                <AvatarMenu role={role} />
              </div>
            </div>
          </header>

          <div className="mx-auto w-full max-w-[1400px] space-y-6 px-4 py-6 sm:px-6 lg:px-8">
            <CalmBanner />
            {children}
          </div>
        </div>
      </div>
    </section>
  );
}

export function RoleShell({ role, title, subtitle, nav, children }: {
  role: Role; title: string; subtitle?: string;
  nav?: RoleNavItem[]; children: React.ReactNode;
}) {
  return (
    <RequireRole roles={[role]}>
      <ShellInner role={role} title={title} subtitle={subtitle}
        nav={nav ?? ROLE_NAV[role]}>
        {children}
      </ShellInner>
    </RequireRole>
  );
}
