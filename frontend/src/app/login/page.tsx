"use client";
/** Screen 5: Login — remember me, forgot password, inline 2FA step for
 * teacher / researcher / psychologist / admin accounts. */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { AuthShell, authCardCls, authInputCls, authLabelCls } from "@/components/auth-shell";
import { postLoginPath, useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { login, completeTwoFactor } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [challenge, setChallenge] = useState<string | null>(null);
  const [devCode, setDevCode] = useState<string | null>(null);
  const [code, setCode] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null); setBusy(true);
    try {
      const user = await login(email.trim(), password, remember);
      router.push(postLoginPath(user));
    } catch (err) {
      const e2 = err as Error & { requires2fa?: boolean; challengeToken?: string; devCode?: string };
      if (e2.requires2fa && e2.challengeToken) {
        setChallenge(e2.challengeToken);
        setDevCode(e2.devCode ?? null);
        if (e2.devCode) setCode(e2.devCode);
      } else {
        setError(err instanceof Error ? err.message : "Login failed. Please try again.");
      }
    } finally { setBusy(false); }
  };

  const submitCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!challenge) return;
    setError(null); setBusy(true);
    try {
      const user = await completeTwoFactor(code.trim(), challenge, remember);
      router.push(postLoginPath(user));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid or expired code.");
    } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Welcome back"
      subtitle="Login to your SkillBridge AI account and continue where you left off.">
      {challenge ? (
        <form onSubmit={submitCode} className={`${authCardCls} space-y-5`}>
          <div className="text-center">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#00b4ff] to-[#0077ff] text-white shadow-[0_10px_24px_rgba(0,144,255,0.45)]">
              <ShieldCheck className="h-7 w-7" aria-hidden /></span>
            <h2 className="mt-3 text-xl font-extrabold">Two-factor verification</h2>
            <p className="mt-1 text-sm text-[#47617f]">
              Enter the one-time code sent to {email}. It expires in 5 minutes.
            </p>
          </div>
          {devCode && (
            <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="status">
              Development mode (no SMTP configured): your code is{" "}
              <strong className="font-mono">{devCode}</strong>. In production this
              arrives by email only.
            </p>
          )}
          {error && (
            <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
              {error}</p>
          )}
          <div>
            <label htmlFor="code" className={authLabelCls}>One-time code</label>
            <input id="code" inputMode="numeric" autoComplete="one-time-code" required
              className={`${authInputCls} text-center font-mono text-lg tracking-[0.3em]`}
              placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} />
          </div>
          <button type="submit" disabled={busy}
            className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white disabled:opacity-60">
            {busy ? "Verifying…" : "Verify & Login"}
            {!busy && <ArrowRight className="h-4 w-4" aria-hidden />}
          </button>
          <button type="button" onClick={() => { setChallenge(null); setCode(""); setError(null); }}
            className="w-full text-center text-sm font-semibold text-[#0077e6] hover:underline">
            Back to login
          </button>
        </form>
      ) : (
        <form onSubmit={submit} noValidate className={`${authCardCls} space-y-5`}>
          {error && (
            <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
              {error}</p>
          )}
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
                className={`${authInputCls} pr-12`} autoComplete="current-password"
                placeholder="Your password" value={password} required
                onChange={(e) => setPassword(e.target.value)} />
              <button type="button" onClick={() => setShow(!show)}
                aria-label={show ? "Hide password" : "Show password"}
                className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1.5 text-[#47617f] transition hover:bg-[#eff6ff] hover:text-[#0077e6]">
                {show ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
              </button>
            </div>
          </div>
          <div className="flex items-center justify-between gap-3">
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium text-[#33507a]">
              <input type="checkbox" checked={remember}
                onChange={(e) => setRemember(e.target.checked)}
                className="h-4 w-4 rounded accent-[#0077e6]" />
              Remember me
            </label>
            <Link href="/forgot-password"
              className="text-sm font-semibold text-[#0077e6] hover:underline">
              Forgot password?</Link>
          </div>
          <button type="submit" disabled={busy}
            className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white disabled:opacity-60">
            {busy ? "Logging in…" : "Login"}
            {!busy && <ArrowRight className="h-4 w-4" aria-hidden />}
          </button>
          <p className="text-center text-sm text-[#47617f]">
            New to SkillBridge AI?{" "}
            <Link href="/join" className="font-semibold text-[#0077e6] hover:underline">
              Create an account</Link>
          </p>
        </form>
      )}
    </AuthShell>
  );
}
