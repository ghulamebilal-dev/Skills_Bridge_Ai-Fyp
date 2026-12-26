"use client";
/** Screen 2: Role Selection — four prominent role cards. */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ArrowRight, Check } from "lucide-react";
import { AuthShell, PUBLIC_ROLES, type PublicRole } from "@/components/auth-shell";

function JoinInner() {
  const router = useRouter();
  const params = useSearchParams();
  const preselected = (params.get("role") ?? "").toUpperCase();
  const [selected, setSelected] = useState<PublicRole | null>(
    PUBLIC_ROLES.some((r) => r.role === preselected) ? (preselected as PublicRole) : null);
  const selectedTitle = PUBLIC_ROLES.find((r) => r.role === selected)?.title;
  return (
    <AuthShell wide title="Choose Your Role"
      subtitle="Tell us who you are so we can tailor your setup, dashboard and tools.">
      <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4" role="radiogroup"
        aria-label="Choose your role">
        {PUBLIC_ROLES.map((r) => {
          const active = selected === r.role;
          return (
            <button key={r.role} type="button" role="radio" aria-checked={active}
              onClick={() => setSelected(r.role)}
              className={`sb-card sb-card-hover group relative p-7 text-left ${
                active ? "!border-[#00c2ff] shadow-[0_0_0_2px_rgba(0,194,255,0.55),0_20px_45px_rgba(0,144,255,0.35)]" : ""}`}>
              {active && (
                <span className="sb-btn-primary absolute right-4 top-4 flex h-7 w-7 items-center justify-center rounded-full text-white">
                  <Check className="h-4 w-4" aria-hidden /></span>
              )}
              <span className={`flex h-16 w-16 items-center justify-center rounded-2xl transition ${
                active
                  ? "bg-gradient-to-br from-[#00b4ff] to-[#0077ff] text-white shadow-[0_10px_24px_rgba(0,144,255,0.45)]"
                  : "bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#062a6e]"}`}>
                <r.icon className="h-8 w-8" aria-hidden /></span>
              <span className="mt-5 block text-xl font-extrabold text-[#0a2540]">{r.title}</span>
              <span className="block font-semibold text-[#0077e6]">{r.tagline}</span>
              <span className="mt-2 block text-sm leading-relaxed text-[#47617f]">{r.body}</span>
            </button>
          );
        })}
      </div>
      <div className="mt-10 text-center">
        <button type="button" disabled={!selected}
          onClick={() => selected && router.push(`/register?role=${selected}`)}
          className="sb-btn-primary inline-flex items-center gap-2 rounded-full px-9 py-3.5 font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
          Continue{selectedTitle ? ` as ${selectedTitle}` : ""}
          <ArrowRight className="h-4 w-4" aria-hidden />
        </button>
        {!selected && <p className="mt-3 text-sm text-blue-100/80">Select a role to continue.</p>}
        <p className="mt-6 text-sm text-blue-100/85">
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-[#00c2ff] hover:underline">Login</Link>
        </p>
      </div>
    </AuthShell>
  );
}

export default function JoinPage() {
  return (
    <Suspense fallback={<p className="p-10 text-center" role="status">Loading…</p>}>
      <JoinInner />
    </Suspense>
  );
}
