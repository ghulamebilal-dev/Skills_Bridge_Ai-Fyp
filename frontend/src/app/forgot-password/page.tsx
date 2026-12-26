"use client";
/** Password recovery: request a reset token (dev token surfaced honestly
 * when SMTP is not configured), then continue to the reset screen. */
import Link from "next/link";
import { useState } from "react";
import { ArrowRight, KeyRound } from "lucide-react";
import { AuthShell, authCardCls, authInputCls, authLabelCls } from "@/components/auth-shell";
import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [devToken, setDevToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const request = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null); setMessage(null); setDevToken(""); setBusy(true);
    try {
      const data = await api<{ detail: string; dev_reset_token?: string }>(
        "/auth/forgot-password",
        { method: "POST", body: JSON.stringify({ email: email.trim() }) });
      setMessage(data.detail);
      if (data.dev_reset_token) setDevToken(data.dev_reset_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed. Please try again.");
    } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Forgot your password?"
      subtitle="Enter your account email and we will send you a password reset link.">
      <form onSubmit={request} className={`${authCardCls} space-y-5`}>
        <div className="text-center">
          <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#00b4ff] to-[#0077ff] text-white shadow-[0_10px_24px_rgba(0,144,255,0.45)]">
            <KeyRound className="h-7 w-7" aria-hidden /></span>
        </div>
        {message && (
          <p role="status" className="rounded-xl border border-[#c9def7] bg-[#eff6ff] px-4 py-3 text-sm text-[#062a6e]">
            {message}</p>
        )}
        {devToken && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="status">
            <p>Development mode: SMTP is not configured, so <strong>no email was
              sent</strong>. Use this development reset token:</p>
            <p className="mt-1 break-all font-mono text-xs">{devToken}</p>
            <Link href={`/reset-password?token=${encodeURIComponent(devToken)}`}
              className="mt-2 inline-flex items-center gap-1 font-semibold text-[#0077e6] hover:underline">
              Continue to set a new password <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          </div>
        )}
        {error && (
          <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
            {error}</p>
        )}
        <div>
          <label htmlFor="email" className={authLabelCls}>Account email</label>
          <input id="email" type="email" required autoComplete="email"
            className={authInputCls} placeholder="you@example.com"
            value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <button type="submit" disabled={busy}
          className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white disabled:opacity-60">
          {busy ? "Sending…" : "Send reset link"}
          {!busy && <ArrowRight className="h-4 w-4" aria-hidden />}
        </button>
        <p className="text-center text-sm text-[#47617f]">
          Remembered it?{" "}
          <Link href="/login" className="font-semibold text-[#0077e6] hover:underline">Login</Link>
          {" · "}
          <Link href="/reset-password" className="font-semibold text-[#0077e6] hover:underline">
            I already have a reset token</Link>
        </p>
      </form>
    </AuthShell>
  );
}
