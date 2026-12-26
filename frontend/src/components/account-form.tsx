"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, ErrorState, Field, Input } from "@/components/ui";

const TIMEZONES = ["Asia/Karachi", "Asia/Dubai", "Asia/Kolkata", "Europe/London", "America/New_York", "UTC"];

/** Shared account-fields form: PATCH /auth/me {full_name, phone, timezone}. */
export function AccountForm() {
  const { user } = useAuth();
  // Remount once the user loads so fields initialise from the account.
  return <AccountFormInner key={user?.id ?? "loading"} />;
}

function AccountFormInner() {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [phone, setPhone] = useState(user?.phone ?? "");
  const [timezone, setTimezone] = useState(user?.timezone || "Asia/Karachi");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null); setSaved(false);
    if (fullName.trim().length < 2) { setError("Enter your full name."); return; }
    setBusy(true);
    try {
      await api("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName.trim(), phone: phone.trim() || null, timezone,
        }),
      });
      await refreshUser();
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally { setBusy(false); }
  };

  return (
    <form onSubmit={save} className="space-y-4">
      {error && <ErrorState message={error} />}
      {saved && (
        <p className="rounded-2xl border border-[#DCE8F7] bg-[#EFF6FF] p-3 text-sm text-[#0A2540]" role="status">
          Saved.</p>)}
      <Field label="Full name">
        <Input autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} /></Field>
      <Field label="Email (cannot be changed here)">
        <Input type="email" disabled value={user?.email ?? ""} /></Field>
      <Field label="Phone">
        <Input type="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} /></Field>
      <Field label="Timezone">
        <Input list="skillbridge-timezones" value={timezone}
          onChange={(e) => setTimezone(e.target.value)} />
        <datalist id="skillbridge-timezones">
          {TIMEZONES.map((tz) => <option key={tz} value={tz} />)}
        </datalist>
      </Field>
      <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save changes"}</Button>
    </form>
  );
}

export function PageShell({ title, subtitle, children }: {
  title: string; subtitle?: string; children: React.ReactNode;
}) {
  return (
    <div className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">{title}</h1>
      {subtitle && <p className="mt-1 text-[#5B7290]">{subtitle}</p>}
      <div className="mt-8">{children}</div>
    </div>
  );
}

export function Card({ title, children }: { title?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-3xl border border-[#DCE8F7] bg-white p-7 shadow-sm">
      {title && <h2 className="mb-4 text-lg font-bold text-[#0A2540]">{title}</h2>}
      {children}
    </section>
  );
}


