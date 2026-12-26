"use client";
/** SCR-P04 (cont.): privileged roles verify a one-time code (API-004). */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { api, saveTokens, verify2fa, type User } from "@/lib/api";
import { postLoginPath, useAuth } from "@/lib/auth";
import { Button, ErrorState, Field, Input } from "@/components/ui";

function Inner() {
  const router = useRouter();
  const params = useSearchParams();
  const { refreshUser } = useAuth();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null); setBusy(true);
    try {
      const data = await verify2fa(code.trim(), params.get("challenge") ?? undefined);
      saveTokens(data.access_token, data.refresh_token);
      await refreshUser();
      const me = await api<User>("/auth/me");
      router.push(postLoginPath(me));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed. Check the code and try again.");
    } finally { setBusy(false); }
  };
  return (
    <div className="mx-auto max-w-md px-4 py-14">
      <div className="text-center">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#2563EB] text-white">
          <ShieldCheck className="h-8 w-8" aria-hidden /></span>
        <h1 className="mt-4 text-3xl font-extrabold text-[#0B1F4B]">Two-factor verification</h1>
        <p className="mt-1 text-sm text-[#475569]">
          Enter the 6-digit code from your authenticator app to finish signing in.
        </p>
      </div>
      {error && <div className="mt-5"><ErrorState message={error} /></div>}
      <form onSubmit={submit}
        className="mt-6 space-y-4 rounded-2xl border border-[#DBEAFE] bg-white p-7 shadow-sm">
        <Field label="One-time code">
          <Input required inputMode="numeric" autoComplete="one-time-code"
            pattern="[0-9]{6}" maxLength={6} placeholder="123456"
            value={code} onChange={(e) => setCode(e.target.value)} /></Field>
        <Button type="submit" disabled={busy || code.length !== 6} className="w-full py-2.5">
          {busy ? "Verifying…" : "Verify and sign in"}</Button>
        <p className="text-center text-sm text-[#475569]">
          <Link href="/login" className="font-semibold text-[#2563EB] hover:underline">
            Back to sign in</Link>
        </p>
      </form>
    </div>
  );
}
export default function TwoFactorPage() {
  return <Suspense fallback={<p className="p-10 text-center text-[#475569]" role="status">Loading…</p>}>
    <Inner /></Suspense>;
}
