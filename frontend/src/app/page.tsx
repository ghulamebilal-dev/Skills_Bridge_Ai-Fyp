"use client";
/** Phase 01 landing page — recreates the approved reference image:
 * navy hero + glowing cap/books illustration, 5-item blue feature bar,
 * How It Works (4 numbered cards), For Everyone role cards, About. */
import Link from "next/link";
import {
  ArrowRight, Atom, BookOpen, Gamepad2, GraduationCap, Heart, Presentation,
  Rocket, Search, Settings, Trophy, User, Users,
} from "lucide-react";

const FEATURES = [
  { icon: BookOpen, label: "Adaptive\nLearning" },
  { icon: Gamepad2, label: "Gamified\nEducation" },
  { icon: Users, label: "Mentorship\n& Guidance" },
  { icon: Search, label: "Research\nAssistance" },
  { icon: Heart, label: "Holistic\nStudent Support" },
];

const STEPS = [
  { n: 1, icon: User, title: "Create Account", body: "Sign up in seconds" },
  { n: 2, icon: Settings, title: "Choose Your Role", body: "Student, Teacher, Mentor..." },
  { n: 3, icon: Rocket, title: "Start Learning", body: "Access personalized tools" },
  { n: 4, icon: Trophy, title: "Achieve More", body: "Track progress & grow" },
];

const ROLES = [
  { role: "STUDENT", icon: GraduationCap, title: "Students", body: "Learn, Practice, and Excel" },
  { role: "TEACHER", icon: Presentation, title: "Teachers", body: "Teach and Inspire" },
  { role: "RESEARCHER", icon: Atom, title: "Researchers / Mentors", body: "Share Knowledge & Guide" },
  { role: "PSYCHOLOGIST", icon: Heart, title: "Psychologists", body: "Support & Empower" },
];

function Waves({ className = "" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 1440 220" preserveAspectRatio="none" aria-hidden>
      <path d="M0,140 C240,60 420,200 720,150 C1020,100 1200,190 1440,90 L1440,220 L0,220 Z"
        fill="rgba(0,144,255,0.20)" />
      <path d="M0,180 C260,110 520,215 820,170 C1100,128 1260,200 1440,140 L1440,220 L0,220 Z"
        fill="rgba(0,194,255,0.16)" />
      <path d="M0,205 C300,150 600,225 900,195 C1150,170 1300,215 1440,180 L1440,220 L0,220 Z"
        fill="#f4f9ff" />
    </svg>
  );
}

export default function HomePage() {
  return (
    <>
      {/* ---------------- Hero (reference top half) ---------------- */}
      <section className="sb-navy-bg relative overflow-hidden text-white">
        <div aria-hidden className="sb-glow pointer-events-none absolute -right-32 top-0 h-96 w-96 rounded-full bg-[#0090ff]/30 blur-3xl" />
        <div aria-hidden className="pointer-events-none absolute -left-40 bottom-24 h-80 w-80 rounded-full bg-[#00c2ff]/20 blur-3xl" />
        <div className="relative mx-auto max-w-[1400px] px-4 sm:px-6 lg:px-12">
          <div className="grid items-center gap-6 pb-10 pt-10 lg:grid-cols-[1fr_1.12fr] lg:pb-6 lg:pt-14">
            <div className="sb-fade-up">
              <h1 className="text-5xl font-extrabold tracking-tight xl:text-[68px] xl:leading-[1.05]">
                SkillBridge <span className="text-[#00c2ff] drop-shadow-[0_0_18px_rgba(0,194,255,0.65)]">AI</span>
              </h1>
              <p className="mt-5 max-w-xl text-[22px] font-semibold leading-snug text-blue-50 xl:text-[28px]">
                An AI-Powered Intelligent Ecosystem for Adaptive Learning,
                Gamified Education, and{" "}
                <span className="text-[#00c2ff]">Holistic Student Support.</span>
              </p>
              <p className="mt-4 text-[15px] text-blue-100/85 xl:text-base">
                Learn smarter, grow faster, and achieve more with the power of AI.
              </p>
              <div className="mt-8 flex flex-wrap gap-4">
                <Link href="/join"
                  className="sb-btn-primary inline-flex items-center gap-2 rounded-full px-8 py-3.5 font-semibold text-white">
                  Get Started <ArrowRight className="h-4 w-4" aria-hidden /></Link>
                <Link href="#features"
                  className="sb-btn-outline inline-flex items-center rounded-full px-8 py-3.5 font-semibold text-white">
                  Explore Features</Link>
              </div>
            </div>
            <div className="sb-fade-up sb-delay-1 relative">
              {/* Cropped from Ameer's approved reference illustration, edges
                  feathered into the navy hero (see README). */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/hero-illustration.png" alt=""
                className="sb-hero-img sb-float mx-auto w-full max-w-[780px] select-none"
                draggable={false} />
            </div>
          </div>

          {/* Feature bar */}
          <div id="features" className="sb-fade-up sb-delay-2 relative z-10 scroll-mt-28 pb-12">
            <div className="sb-feature-bar grid grid-cols-2 rounded-2xl px-2 py-2 sm:grid-cols-3 lg:grid-cols-5">
              {FEATURES.map((f, i) => (
                <div key={f.label}
                  className={`flex flex-col items-center gap-2 px-3 py-4 text-center ${
                    i > 0 ? "lg:border-l lg:border-white/25" : ""}`}>
                  <f.icon className="h-8 w-8 text-white drop-shadow-[0_0_8px_rgba(255,255,255,0.6)]" aria-hidden />
                  <span className="whitespace-pre-line text-[15px] font-semibold leading-tight text-white">
                    {f.label}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
        <Waves className="pointer-events-none absolute inset-x-0 bottom-0 h-14 w-full lg:h-20" />
      </section>

      {/* ---------------- How it works + roles (reference lower half) ---------------- */}
      <section className="relative overflow-hidden bg-gradient-to-b from-white via-[#eef6ff] to-[#e2f0ff]">
        <div className="relative mx-auto max-w-[1400px] px-4 pb-16 pt-12 sm:px-6 lg:px-12">
          <div id="how-it-works" className="scroll-mt-28">
            <div className="flex items-center justify-center gap-4">
              <span aria-hidden className="hidden h-px w-24 bg-gradient-to-r from-transparent to-[#0090ff] sm:block" />
              <span aria-hidden className="hidden h-1.5 w-1.5 rounded-full bg-[#0090ff] sm:block" />
              <h2 className="text-center text-3xl font-extrabold text-[#062a6e] xl:text-4xl">
                How SkillBridge AI Works?
              </h2>
              <span aria-hidden className="hidden h-1.5 w-1.5 rounded-full bg-[#0090ff] sm:block" />
              <span aria-hidden className="hidden h-px w-24 bg-gradient-to-l from-transparent to-[#0090ff] sm:block" />
            </div>
            <p className="mt-2 text-center text-[15px] text-[#33507a]">
              A simple and powerful journey towards your goals
            </p>

            <div className="relative mt-12 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((s, i) => (
                <div key={s.n} className="relative">
                  <div className="sb-card sb-card-hover relative px-6 pb-7 pt-10 text-center">
                    <span className="absolute -top-4 left-1/2 flex h-8 w-8 -translate-x-1/2 items-center justify-center rounded-full bg-gradient-to-br from-[#00b4ff] to-[#0077ff] text-sm font-bold text-white shadow-[0_6px_16px_rgba(0,144,255,0.5)]">
                      {s.n}</span>
                    <s.icon className="mx-auto h-9 w-9 text-[#062a6e]" aria-hidden />
                    <h3 className="mt-3 text-lg font-bold text-[#0a2540]">{s.title}</h3>
                    <p className="mt-1 text-sm text-[#47617f]">{s.body}</p>
                  </div>
                  {i < STEPS.length - 1 && (
                    <ArrowRight aria-hidden
                      className="absolute -right-8 top-1/2 hidden h-6 w-6 -translate-y-1/2 text-[#0090ff] lg:block" />
                  )}
                </div>
              ))}
            </div>
          </div>

          <div id="our-roles" className="mt-16 scroll-mt-28">
            <h2 className="text-center text-2xl font-extrabold text-[#062a6e] xl:text-[28px]">
              For Everyone, Everywhere
            </h2>
            <p className="mt-1.5 text-center text-[15px] text-[#33507a]">
              A complete learning ecosystem for every learner and professional
            </p>
            <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {ROLES.map((r) => (
                <Link key={r.role} href={`/join?role=${r.role}`}
                  className="sb-card sb-card-hover group flex items-center gap-4 p-5"
                  aria-label={`Join as ${r.title}`}>
                  <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#062a6e] shadow-inner">
                    <r.icon className="h-7 w-7" aria-hidden /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-bold leading-tight text-[#0a2540]">{r.title}</span>
                    <span className="mt-0.5 block text-[13px] leading-snug text-[#47617f]">{r.body}</span>
                  </span>
                  <span className="sb-btn-primary flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white transition group-hover:translate-x-0.5">
                    <ArrowRight className="h-4 w-4" aria-hidden /></span>
                </Link>
              ))}
            </div>
          </div>

          {/* About (nav anchor; same identity, below the reference layout) */}
          <div id="about" className="mt-20 scroll-mt-28">
            <div className="sb-navy-bg relative overflow-hidden rounded-3xl px-6 py-10 text-white shadow-[0_24px_50px_rgba(2,11,46,0.35)] sm:px-10">
              <div aria-hidden className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-[#0090ff]/30 blur-3xl" />
              <div className="relative grid items-center gap-8 lg:grid-cols-[1.4fr_1fr]">
                <div>
                  <h2 className="text-2xl font-extrabold xl:text-3xl">
                    About SkillBridge <span className="text-[#00c2ff]">AI</span>
                  </h2>
                  <p className="mt-3 max-w-2xl text-blue-100/90">
                    SkillBridge AI brings adaptive learning, gamified education,
                    mentorship and research assistance, and holistic student
                    support into one intelligent ecosystem — connecting students
                    with verified teachers, researchers and mentors, and
                    psychologists in a single, trusted platform.
                  </p>
                  <div className="mt-6 flex flex-wrap gap-3">
                    <Link href="/join"
                      className="sb-btn-primary inline-flex items-center gap-2 rounded-full px-7 py-3 font-semibold text-white">
                      Get Started <ArrowRight className="h-4 w-4" aria-hidden /></Link>
                    <Link href="/about"
                      className="sb-btn-outline inline-flex items-center rounded-full px-7 py-3 font-semibold text-white">
                      Learn More</Link>
                  </div>
                </div>
                <ul className="grid gap-3 text-sm">
                  {["Admin-verified teachers, researchers & psychologists",
                    "Personalized, adaptive learning journeys",
                    "Mentorship and research guidance",
                    "Holistic wellbeing support with privacy first"].map((item) => (
                    <li key={item}
                      className="flex items-center gap-3 rounded-2xl border border-cyan-400/20 bg-white/5 px-4 py-3 backdrop-blur">
                      <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-[#00c2ff] shadow-[0_0_8px_rgba(0,194,255,0.9)]" />
                      {item}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
