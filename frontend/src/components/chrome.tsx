"use client";
/** Phase 01 chrome: deep-navy header + footer matching the approved
 * reference (logo, Home/Features/How It Works/Our Roles/About,
 * Login outline pill + Get Started cyan gradient pill). */
import Link from "next/link";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { Bell, GraduationCap, Menu, X } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { dashboardPath, useAuth } from "@/lib/auth";

const NAV = [
  { href: "/", label: "Home" },
  { href: "/#features", label: "Features" },
  { href: "/#how-it-works", label: "How It Works" },
  { href: "/#our-roles", label: "Our Roles" },
  { href: "/#about", label: "About" },
];

const DASHBOARD_PREFIXES = ["/dashboard", "/admin", "/student", "/expert",
  "/psychologist", "/researcher"];
const isDashboard = (pathname: string | null) =>
  DASHBOARD_PREFIXES.some((r) => pathname?.startsWith(r));

export function Logo({ dark = true }: { dark?: boolean }) {
  return (
    <Link href="/" className="flex shrink-0 items-center gap-2.5 whitespace-nowrap"
      aria-label="SkillBridge AI home">
      <GraduationCap className="h-9 w-9 text-[#00c2ff] drop-shadow-[0_0_8px_rgba(0,194,255,0.8)]"
        aria-hidden />
      <span className={`text-xl font-extrabold tracking-tight ${dark ? "text-white" : "text-[#0a2540]"}`}>
        SkillBridge <span className="text-[#00c2ff]">AI</span>
      </span>
    </Link>
  );
}

export function Header() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const { data: notifications } = useQuery({
    queryKey: ["notifications"], enabled: !!user,
    queryFn: () => api<{ unread: number }>("/notifications"),
  });
  if (isDashboard(pathname)) return null;
  return (
    <header className="sb-navy-bg sticky top-0 z-40 border-b border-cyan-400/10 shadow-[0_6px_30px_rgba(2,11,46,0.45)]">
      <div className="mx-auto flex max-w-[1400px] items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-12">
        <Logo />
        <nav className="hidden items-center gap-8 lg:flex" aria-label="Main">
          {NAV.map((item) => {
            const active = item.label === "Home" && pathname === "/";
            return (
              <Link key={item.label} href={item.href}
                aria-current={active ? "page" : undefined}
                className={`relative whitespace-nowrap pb-1 text-[15px] transition hover:text-[#00c2ff] ${
                  active ? "font-semibold text-white" : "font-medium text-blue-100/90"}`}>
                {item.label}
                {active && (
                  <span className="absolute inset-x-0 -bottom-0.5 h-0.5 rounded bg-[#00c2ff] shadow-[0_0_10px_rgba(0,194,255,0.9)]" />
                )}
              </Link>
            );
          })}
        </nav>
        <div className="hidden items-center gap-3 lg:flex">
          {user ? (
            <>
              <Link href="/notifications"
                className="relative rounded-full p-2 text-blue-100 transition hover:bg-white/10"
                aria-label="Notifications">
                <Bell className="h-5 w-5" />
                {!!notifications?.unread && (
                  <span className="absolute -right-0.5 -top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-[#0090ff] text-[11px] font-bold text-white">
                    {notifications.unread}</span>)}
              </Link>
              <Link href={dashboardPath(user)}
                className="sb-btn-outline whitespace-nowrap rounded-full px-5 py-2 text-sm font-semibold text-white">
                {user.full_name.split(" ")[0]} · Dashboard</Link>
              <button onClick={() => void logout()}
                className="sb-btn-primary whitespace-nowrap rounded-full px-5 py-2 text-sm font-semibold text-white">
                Log out</button>
            </>
          ) : (
            <>
              <Link href="/login"
                className="sb-btn-outline whitespace-nowrap rounded-full px-6 py-2 text-sm font-semibold text-white">
                Login</Link>
              <Link href="/join"
                className="sb-btn-primary whitespace-nowrap rounded-full px-6 py-2 text-sm font-semibold text-white">
                Get Started</Link>
            </>
          )}
        </div>
        <button className="rounded-lg p-2 text-white lg:hidden" onClick={() => setOpen(!open)}
          aria-expanded={open} aria-label="Toggle menu">
          {open ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
        </button>
      </div>
      {open && (
        <nav className="border-t border-cyan-400/10 px-4 py-3 lg:hidden" aria-label="Mobile">
          {NAV.map((item) => (
            <Link key={item.label} href={item.href} onClick={() => setOpen(false)}
              className="block py-2 font-medium text-blue-50">{item.label}</Link>
          ))}
          {user ? (
            <>
              <Link href={dashboardPath(user)} onClick={() => setOpen(false)}
                className="block py-2 font-semibold text-white">Dashboard</Link>
              <button onClick={() => void logout()} className="py-2 font-semibold text-[#00c2ff]">
                Log out</button>
            </>
          ) : (
            <>
              <Link href="/login" onClick={() => setOpen(false)}
                className="block py-2 font-semibold text-white">Login</Link>
              <Link href="/join" onClick={() => setOpen(false)}
                className="block py-2 font-semibold text-[#00c2ff]">Get Started</Link>
            </>
          )}
        </nav>
      )}
    </header>
  );
}

function GithubIcon() {
  return (<svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden>
    <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.55v-2.17c-3.2.7-3.87-1.36-3.87-1.36-.52-1.33-1.28-1.68-1.28-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.19 1.76 1.19 1.03 1.76 2.69 1.25 3.35.96.1-.75.4-1.25.72-1.54-2.55-.29-5.23-1.28-5.23-5.68 0-1.26.45-2.28 1.19-3.09-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.83 1.19 3.09 0 4.41-2.69 5.38-5.25 1.28.41.36.78 1.06 0 2.14v3.17c0 .31.21.67.8.55A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
  </svg>);
}
function LinkedinIcon() {
  return (<svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden>
    <path d="M20.45 20.45h-3.55v-5.57c0-1.33-.03-3.04-1.85-3.04-1.86 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.47-.9 1.63-1.85 3.36-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28ZM5.34 7.43a2.06 2.06 0 1 1 0-4.12 2.06 2.06 0 0 1 0 4.12ZM7.12 20.45H3.55V9h3.57v11.45Z" />
  </svg>);
}
function YoutubeIcon() {
  return (<svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden>
    <path d="M23.5 6.19a3.02 3.02 0 0 0-2.12-2.14C19.5 3.55 12 3.55 12 3.55s-7.5 0-9.38.5A3.02 3.02 0 0 0 .5 6.19C0 8.07 0 12 0 12s0 3.93.5 5.81a3.02 3.02 0 0 0 2.12 2.14c1.88.5 9.38.5 9.38.5s7.5 0 9.38-.5a3.02 3.02 0 0 0 2.12-2.14C24 15.93 24 12 24 12s0-3.93-.5-5.81ZM9.55 15.57V8.43L15.82 12l-6.27 3.57Z" />
  </svg>);
}

export function Footer() {
  const pathname = usePathname();
  if (isDashboard(pathname)) return null;
  return (
    <footer className="sb-navy-bg text-white">
      <div className="mx-auto flex max-w-[1400px] flex-col items-center justify-between gap-4 px-4 py-5 sm:px-6 lg:flex-row lg:px-12">
        <Logo />
        <p className="text-sm text-blue-100/85">
          © 2027 SkillBridge AI. All rights reserved.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-sm text-blue-100/85">
          <Link href="/privacy" className="transition hover:text-[#00c2ff]">Privacy Policy</Link>
          <span aria-hidden className="text-cyan-400/40">|</span>
          <Link href="/terms" className="transition hover:text-[#00c2ff]">Terms of Service</Link>
          <span aria-hidden className="text-cyan-400/40">|</span>
          <Link href="/contact" className="transition hover:text-[#00c2ff]">Contact Us</Link>
          <span aria-hidden className="mx-1 hidden h-5 w-px bg-cyan-400/25 sm:block" />
          <a href="https://github.com" target="_blank" rel="noreferrer" aria-label="SkillBridge AI on GitHub"
            className="transition hover:text-[#00c2ff]"><GithubIcon /></a>
          <a href="https://www.linkedin.com" target="_blank" rel="noreferrer" aria-label="SkillBridge AI on LinkedIn"
            className="transition hover:text-[#00c2ff]"><LinkedinIcon /></a>
          <a href="https://www.youtube.com" target="_blank" rel="noreferrer" aria-label="SkillBridge AI on YouTube"
            className="transition hover:text-[#00c2ff]"><YoutubeIcon /></a>
        </div>
      </div>
    </footer>
  );
}
