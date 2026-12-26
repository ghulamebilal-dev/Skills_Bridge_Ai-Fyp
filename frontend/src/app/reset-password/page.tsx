"use client";
/** Set a new password with the emailed (or dev) reset token. */
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ArrowRight, Eye, EyeOff, KeyRound } from "lucide-react";
import { AuthShell, authCardCls, authInputCls, authLabelCls } from "@/components/auth-shell";
import { resetPasswordWithToken } from "@/lib/api";

function Inner() {
  const params = useSearchParams();
  const [token, setToken] = useState(params.get("token") ?? "");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null); setMessage(null);
    if (password !== confirm) { setError("Passwords do not match."); return; }
    if (password.length < 8 || !/\d/.test(password) || !/[A-Za-z]/.test(password)) {
      setError("Password must be at least 8 characters with letters and numbers.");
      return;
    }
    setBusy(true);
    try {
      const d = await resetPasswordWithToken(token.trim(), password);
      setMessage(d.detail || "Password updated. Login with your new password.");
    } catch (err) {
      setError(err instanceof Error ? err.message
        : "This reset link is invalid or has expired. Request a new one.");
    } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Set a new password"
      subtitle="Use the reset token from your email to choose a new password.">
      <form onSubmit={submit} className={`${authCardCls} space-y-5`}>
        <div className="text-center">
          <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#00b4ff] to-[#0077ff] text-white shadow-[0_10px_24px_rgba(0,144,255,0.45)]">
            <KeyRound className="h-7 w-7" aria-hidden /></span>
        </div>
        {message && (
          <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {message}{" "}
            <Link href="/login" className="font-semibold text-[#0077e6] hover:underline">Login</Link>
          </p>
        )}
        {error && (
          <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
            {error}</p>
        )}
        <div>
          <label htmlFor="token" className={authLabelCls}>Reset token</label>
          <input id="token" required className={`${authInputCls} font-mono text-sm`}
            placeholder="Paste the token from your email"
            value={token} onChange={(e) => setToken(e.target.value)} />
        </div>
        <div>
          <label htmlFor="password" className={authLabelCls}>New password</label>
          <div className="relative">
            <input id="password" type={show ? "text" : "password"} required
              autoComplete="new-password" className={`${authInputCls} pr-12`}
              placeholder="At least 8 characters, letters + numbers"
              value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="button" onClick={() => setShow(!show)}
              aria-label={show ? "Hide password" : "Show password"}
              className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1.5 text-[#47617f] transition hover:bg-[#eff6ff] hover:text-[#0077e6]">
              {show ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          </div>
        </div>
        <div>
          <label htmlFor="confirm" className={authLabelCls}>Confirm new password</label>
          <input id="confirm" type={show ? "text" : "password"} required
            autoComplete="new-password" className={authInputCls}
            placeholder="Repeat your new password"
            value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </div>
        <button type="submit" disabled={busy}
          className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white disabled:opacity-60">
          {busy ? "Updating…" : "Set new password"}
          {!busy && <ArrowRight className="h-4 w-4" aria-hidden />}
        </button>
        <p className="text-center text-sm text-[#47617f]">
          Need a new link?{" "}
          <Link href="/forgot-password" className="font-semibold text-[#0077e6] hover:underline">
            Request one</Link>
        </p>
      </form>
    </AuthShell>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<p className="p-10 text-center" role="status">Loading…</p>}>
      <Inner />
    </Suspense>
  );
}
