"use client";
/** Shared Phase 01 auth layout: navy identity panel (reference illustration)
 * beside a white rounded card. Used by role selection, register, verify,
 * login, forgot/reset password so every auth screen matches the reference. */
import { Atom, GraduationCap, Heart, Presentation } from "lucide-react";

export type PublicRole = "STUDENT" | "TEACHER" | "RESEARCHER" | "PSYCHOLOGIST";

export const PUBLIC_ROLES: {
  role: PublicRole; icon: typeof GraduationCap; title: string;
  tagline: string; body: string;
}[] = [
  { role: "STUDENT", icon: GraduationCap, title: "Student",
    tagline: "Learn, Practice, and Excel",
    body: "Personalized learning path, verified teachers, adaptive practice, gamified progress and wellbeing support." },
  { role: "TEACHER", icon: Presentation, title: "Teacher / Expert",
    tagline: "Teach and Inspire",
    body: "A verified profile, your own courses and services, students, bookings and earnings in one dashboard." },
  { role: "RESEARCHER", icon: Atom, title: "Researcher / Mentor",
    tagline: "Share Knowledge & Guide",
    body: "A verified research profile, mentorship requests from students, and research resources and interests." },
  { role: "PSYCHOLOGIST", icon: Heart, title: "Psychologist",
    tagline: "Support & Empower",
    body: "A verified practice profile, consultation sessions, clients and wellbeing resources." },
];

export function AuthShell({ title, subtitle, children, wide = false }: {
  title: string; subtitle: string; children: React.ReactNode; wide?: boolean;
}) {
  return (
    <section className="sb-navy-bg relative flex min-h-[82vh] items-center overflow-hidden text-white">
      <div aria-hidden className="sb-glow pointer-events-none absolute -right-32 top-0 h-96 w-96 rounded-full bg-[#0090ff]/30 blur-3xl" />
      <div aria-hidden className="pointer-events-none absolute -left-40 bottom-0 h-80 w-80 rounded-full bg-[#00c2ff]/20 blur-3xl" />
      <div className={`relative mx-auto grid w-full max-w-[1400px] items-center gap-10 px-4 py-12 sm:px-6 lg:px-12 lg:py-16 ${
        wide ? "" : "lg:grid-cols-[1fr_1fr]"}`}>
        {!wide && (
          <div className="sb-fade-up hidden lg:block">
            <h2 className="text-4xl font-extrabold tracking-tight xl:text-5xl">
              SkillBridge <span className="text-[#00c2ff]">AI</span>
            </h2>
            <p className="mt-4 max-w-md text-lg font-medium leading-snug text-blue-50">
              An AI-Powered Intelligent Ecosystem for Adaptive Learning,
              Gamified Education, and{" "}
              <span className="text-[#00c2ff]">Holistic Student Support.</span>
            </p>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/hero-illustration.png" alt="" draggable={false}
              className="sb-hero-img sb-float mt-6 w-full max-w-[620px] select-none" />
          </div>
        )}
        <div className={`sb-fade-up sb-delay-1 mx-auto w-full ${wide ? "max-w-6xl" : "max-w-xl"}`}>
          <div className="text-center lg:text-left">
            <h1 className="text-3xl font-extrabold tracking-tight xl:text-4xl">{title}</h1>
            <p className="mt-2 text-blue-100/85">{subtitle}</p>
          </div>
          <div className="mt-7">{children}</div>
        </div>
      </div>
    </section>
  );
}

export const authCardCls =
  "rounded-3xl border border-cyan-300/25 bg-white p-6 text-[#0a2540] shadow-[0_24px_60px_rgba(0,20,80,0.45)] sm:p-8";
export const authInputCls =
  "w-full rounded-xl border border-[#c9def7] bg-[#f7fbff] px-4 py-3 text-[15px] text-[#0a2540] placeholder:text-[#7d97b5] transition focus:border-[#00c2ff] focus:bg-white focus:outline-none focus:ring-4 focus:ring-cyan-400/20";
export const authLabelCls = "mb-1.5 block text-sm font-semibold text-[#0a2540]";
