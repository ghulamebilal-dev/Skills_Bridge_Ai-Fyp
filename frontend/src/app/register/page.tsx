"use client";
/** Screen 3: Registration — real backend registration, then email
 * verification. Role arrives from role selection and stays changeable. */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import {
  AuthShell, PUBLIC_ROLES, authCardCls, authInputCls, authLabelCls,
  type PublicRole,
} from "@/components/auth-shell";
import { useAuth } from "@/lib/auth";

function strength(password: string): { score: number; label: string } {
  let score = 0;
  if (password.length >= 8) score++;
  if (password.length >= 12) score++;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score++;
  if (/\d/.test(password)) score++;
  if (/[^A-Za-z0-9]/.test(password)) score++;
  return { score, label: ["Too weak", "Weak", "Fair", "Good", "Strong", "Excellent"][score] };
}

function RegisterInner() {
  const params = useSearchParams();
  const router = useRouter();
  const { registerDetailed } = useAuth();
  const raw = (params.get("role") ?? "STUDENT").toUpperCase();
  const [role, setRole] = useState<PublicRole>(
    PUBLIC_ROLES.some((r) => r.role === raw) ? (raw as PublicRole) : "STUDENT");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const s = strength(password);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (fullName.trim().length < 2) { setError("Please enter your full name."); return; }
    if (password.length < 8 || !/\d/.test(password) || !/[A-Za-z]/.test(password)) {
      setError("Password must be at least 8 characters with letters and numbers.");
      return;
    }
    setBusy(true);
    try {
      const result = await registerDetailed({
        email: email.trim(), password, full_name: fullName.trim(), role,
      });
      const q = new URLSearchParams({ email: email.trim() });
      if (result.devVerificationToken) q.set("devToken", result.devVerificationToken);
      q.set("sent", (result.verificationEmailSent || result.verificationEmailQueued) ? "1" : "0");
      router.push(`/verify-email?${q.toString()}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed. Please try again.");
    } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Create your account"
      subtitle="Sign up in seconds and start your SkillBridge AI journey.">
      <form onSubmit={submit} noValidate className={`${authCardCls} space-y-5`}>
        {error && (
          <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
            {error}</p>
        )}
        <div>
          <label htmlFor="full-name" className={authLabelCls}>Full name</label>
          <input id="full-name" className={authInputCls} autoComplete="name"
            placeholder="Your full name" value={fullName} required
            onChange={(e) => setFullName(e.target.value)} />
        </div>
        <div>
          <label htmlFor="email" className={authLabelCls}>Email</label>
          <input id="email" type="email" className={authInputCls} autoComplete="email"
            placeholder="you@example.com" value={email} required
            onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <label htmlFor="password" className={authLabelCls}>Password</label>
          <div className="relative">
            <input id="password" type={show ? "text" : "password"}
              className={`${authInputCls} pr-12`} autoComplete="new-password"
              placeholder="At least 8 characters, letters + numbers"
              value={password} required onChange={(e) => setPassword(e.target.value)} />
            <button type="button" onClick={() => setShow(!show)}
              aria-label={show ? "Hide password" : "Show password"}
              className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1.5 text-[#47617f] transition hover:bg-[#eff6ff] hover:text-[#0077e6]">
              {show ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          </div>
          {password && (
            <div className="mt-2" aria-live="polite">
              <div className="flex gap-1.5">
                {[1, 2, 3, 4, 5].map((i) => (
                  <span key={i} className={`h-1.5 flex-1 rounded-full transition ${
                    i <= s.score ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff]" : "bg-[#d7e7fa]"}`} />
                ))}
              </div>
              <p className="mt-1 text-xs font-medium text-[#47617f]">Password strength: {s.label}</p>
            </div>
          )}
        </div>
        <div>
          <span className={authLabelCls} id="role-label">I am joining as</span>
          <div className="grid grid-cols-2 gap-2.5" role="radiogroup" aria-labelledby="role-label">
            {PUBLIC_ROLES.map((r) => {
              const active = role === r.role;
              return (
                <button key={r.role} type="button" role="radio" aria-checked={active}
                  onClick={() => setRole(r.role)}
                  className={`flex items-center gap-2.5 rounded-xl border px-3.5 py-3 text-left text-sm font-semibold transition ${
                    active
                      ? "border-[#00c2ff] bg-[#eff8ff] text-[#062a6e] shadow-[0_0_0_2px_rgba(0,194,255,0.35)]"
                      : "border-[#c9def7] bg-white text-[#47617f] hover:border-[#00c2ff]/60"}`}>
                  <r.icon className={`h-5 w-5 shrink-0 ${active ? "text-[#0077e6]" : ""}`} aria-hidden />
                  {r.title}
                </button>
              );
            })}
          </div>
        </div>
        <button type="submit" disabled={busy}
          className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60">
          {busy ? "Creating your account…" : "Create Account"}
          {!busy && <ArrowRight className="h-4 w-4" aria-hidden />}
        </button>
        <p className="text-center text-sm text-[#47617f]">
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-[#0077e6] hover:underline">Login</Link>
          {" · "}
          <Link href="/join" className="font-semibold text-[#0077e6] hover:underline">Change role</Link>
        </p>
      </form>
    </AuthShell>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={<p className="p-10 text-center" role="status">Loading…</p>}>
      <RegisterInner />
    </Suspense>
  );
}
