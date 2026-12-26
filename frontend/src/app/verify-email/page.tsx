"use client";
/** Screen 4: Email Verification — instructions, status check, resend.
 * In dev without SMTP the server returns a clearly-labelled dev token;
 * we never claim an email was sent when it was not. */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ArrowRight, CheckCircle2, MailCheck, RefreshCw } from "lucide-react";
import { AuthShell, authCardCls, authInputCls, authLabelCls } from "@/components/auth-shell";
import { api, verifyEmailToken } from "@/lib/api";
import { dashboardPath, useAuth } from "@/lib/auth";

function Inner() {
  const params = useSearchParams();
  const router = useRouter();
  const { user, refreshUser } = useAuth();
  const [resendEmail, setResendEmail] = useState(params.get("email") ?? "");
  const email = resendEmail || user?.email || "";
  const emailSent = params.get("sent") === "1";
  const emailNotSent = params.get("sent") === "0";
  const [token, setToken] = useState(params.get("token") ?? params.get("devToken") ?? "");
  const [devToken, setDevToken] = useState(params.get("devToken") ?? "");
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [message, setMessage] = useState("");
  const [resendNote, setResendNote] = useState("");
  const tried = useRef(false);

  const verify = useCallback(async (t: string) => {
    if (!t.trim()) return;
    setState("busy"); setMessage("");
    try {
      const d = await verifyEmailToken(t.trim());
      setMessage(d.detail || "Your email is verified.");
      setState("done");
      await refreshUser();
    } catch (e) {
      setMessage(e instanceof Error ? e.message
        : "This verification link is invalid or has expired.");
      setState("error");
    }
  }, [refreshUser]);

  // Link flow: /verify-email?token=... verifies automatically.
  useEffect(() => {
    const t = params.get("token");
    if (t && !tried.current) { tried.current = true; void verify(t); }
  }, [params, verify]);

  // Status poll while signed in and not yet verified.
  useEffect(() => {
    if (!user || user.email_verified || state === "done") return;
    const id = setInterval(() => { void refreshUser(); }, 5000);
    return () => clearInterval(id);
  }, [user, state, refreshUser]);

  const verified = state === "done" || !!user?.email_verified;

  const resend = async () => {
    setResendNote("");
    try {
      const d = await api<{
        detail: string; email_sent?: boolean; email_queued?: boolean;
        dev_email_verification_token?: string;
      }>("/auth/resend-verification", {
        method: "POST", body: JSON.stringify({ email }),
      });
      setResendNote((d.email_sent || d.email_queued)
        ? "Verification email sent. Check your inbox and spam folder."
        : "No email was sent. Configure SMTP on the server, or use the development token if provided.");
      if (d.dev_email_verification_token) {
        setDevToken(d.dev_email_verification_token);
        setToken(d.dev_email_verification_token);
      }
    } catch (e) {
      setResendNote(e instanceof Error ? e.message
        : "Could not resend. Please login first, then try again.");
    }
  };

  return (
    <AuthShell title="Verify your email"
      subtitle={email
        ? `We need to confirm ${email} belongs to you before your account is fully active.`
        : "Confirm your email address to fully activate your account."}>
      <div className={`${authCardCls} space-y-5`}>
        <div className="text-center">
          <span className={`mx-auto flex h-16 w-16 items-center justify-center rounded-2xl text-white shadow-[0_10px_24px_rgba(0,144,255,0.45)] ${
            verified ? "bg-gradient-to-br from-emerald-400 to-emerald-600"
              : "bg-gradient-to-br from-[#00b4ff] to-[#0077ff]"}`}>
            {verified
              ? <CheckCircle2 className="h-8 w-8" aria-hidden />
              : <MailCheck className="h-8 w-8" aria-hidden />}
          </span>
          <h2 className="mt-3 text-xl font-extrabold">
            {verified ? "Email verified" : "Check your inbox"}
          </h2>
          <p className="mt-1 text-sm text-[#47617f]" role="status">
            {verified
              ? (message || "Your email address is confirmed. You are ready to go.")
              : emailSent
                ? `A verification email was sent to ${email}. Open the link in it, or paste the token below.`
                : emailNotSent
                  ? "No verification email was sent. Configure SMTP or use Resend after the server is configured."
                  : "Open the verification link from your email, or paste the verification token below."}
          </p>
          {!verified && user && (
            <p className="mt-2 inline-flex items-center gap-2 rounded-full bg-[#eff6ff] px-3 py-1 text-xs font-semibold text-[#0077e6]">
              <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden />
              Waiting for verification… status refreshes automatically
            </p>
          )}
        </div>

        {!verified && devToken && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="status">
            Development mode: SMTP is not configured on this server, so{" "}
            <strong>no email was sent</strong>. Your development verification
            token is pre-filled below (EXPOSE_DEV_TOKENS). In production this
            token arrives by email only.
          </p>
        )}
        {!verified && state === "error" && (
          <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
            {message}</p>
        )}
        {resendNote && (
          <p role="status" className="rounded-xl border border-[#c9def7] bg-[#eff6ff] px-4 py-3 text-sm text-[#062a6e]">
            {resendNote}</p>
        )}

        {verified ? (
          <div className="space-y-3">
            {user ? (
              <button type="button" onClick={() => router.push(dashboardPath(user))}
                className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white">
                Go to my dashboard <ArrowRight className="h-4 w-4" aria-hidden />
              </button>
            ) : (
              <Link href="/login"
                className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white">
                Login <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            )}
          </div>
        ) : (
          <>
            <div>
              <label htmlFor="resend-email" className={authLabelCls}>Email address</label>
              <input id="resend-email" type="email" className={authInputCls}
                autoComplete="email" value={email}
                onChange={(e) => setResendEmail(e.target.value)} />
            </div>
            <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void verify(token); }}>
              <div>
                <label htmlFor="token" className={authLabelCls}>Verification token</label>
                <input id="token" className={`${authInputCls} font-mono text-sm`}
                  placeholder="Paste the token from your email"
                  value={token} required onChange={(e) => setToken(e.target.value)} />
              </div>
              <button type="submit" disabled={state === "busy"}
                className="sb-btn-primary flex w-full items-center justify-center gap-2 rounded-full py-3.5 font-semibold text-white disabled:opacity-60">
                {state === "busy" ? "Verifying…" : "Verify email"}
                {state !== "busy" && <ArrowRight className="h-4 w-4" aria-hidden />}
              </button>
            </form>
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <button type="button" onClick={() => void resend()}
                className="font-semibold text-[#0077e6] hover:underline">
                Resend verification email
              </button>
              {user ? (
                <button type="button" onClick={() => router.push(dashboardPath(user))}
                  className="font-semibold text-[#47617f] hover:underline">
                  Continue to dashboard
                </button>
              ) : (
                <Link href="/login" className="font-semibold text-[#47617f] hover:underline">
                  Login instead
                </Link>
              )}
            </div>
          </>
        )}
      </div>
    </AuthShell>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<p className="p-10 text-center" role="status">Loading…</p>}>
      <Inner />
    </Suspense>
  );
}
