"use client";
/**
 * Blueprint Section 3.3 component library additions + Section 3.5 calm mode.
 * Tokens: Navy #0B1F4B, Blue600 #2563EB, Blue700 #1D4ED8, Sky100 #DBEAFE,
 * Ice50 #EFF6FF, Slate600 #475569, Green600 #16A34A, Amber600 #D97706,
 * Red600 #DC2626, Teal700 #0F766E (wellbeing / calm).
 */
import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Leaf, ShieldCheck } from "lucide-react";
import { api, pkr } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Citation } from "@/lib/ai";

/* ---------------- Calm mode (3.5) ---------------- */
interface CalmState { calm: boolean; setCalm: (v: boolean) => Promise<void> }
const CalmCtx = createContext<CalmState>({ calm: false, setCalm: async () => {} });
export const useCalm = () => useContext(CalmCtx);

export function CalmProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [override, setOverride] = useState<boolean | null>(null);
  const prefs = useQuery({
    queryKey: ["calm-mode", user?.id],
    enabled: user?.role === "STUDENT",
    retry: false,
    queryFn: () => api<{ calm_mode?: boolean }>("/gamification/me"),
  });
  const calm = override ?? prefs.data?.calm_mode ?? false;
  useEffect(() => {
    document.documentElement.dataset.calm = calm ? "true" : "false";
    return () => { delete document.documentElement.dataset.calm; };
  }, [calm]);
  const setCalm = useCallback(async (v: boolean) => {
    setOverride(v);
    try {
      await api("/students/me/preferences", {
        method: "PUT", body: JSON.stringify({ calm_mode: v }),
      });
      void queryClient.invalidateQueries({ queryKey: ["gamification-me"] });
      void queryClient.invalidateQueries({ queryKey: ["gamification"] });
    } catch { /* local state still applies for this session */ }
  }, [queryClient]);
  return (
    <CalmCtx.Provider value={{ calm, setCalm }}>
      <div data-calm={calm ? "true" : "false"}>{children}</div>
    </CalmCtx.Provider>
  );
}

/** Soft teal notice shown when calm mode is on, with a one-click switch off. */
export function CalmBanner() {
  const { calm, setCalm } = useCalm();
  if (!calm) return null;
  return (
    <div role="status" className="flex flex-wrap items-center gap-3 rounded-2xl border border-teal-200 bg-[#F0FDFA] px-4 py-3 text-sm text-[#0F766E]">
      <Leaf className="h-5 w-5 shrink-0" aria-hidden />
      <p className="min-w-0 flex-1">
        <strong>Calm mode is on.</strong> Streaks, rankings and countdowns are hidden.
        Your XP and badges are still here, at your own pace.
      </p>
      <button type="button" onClick={() => void setCalm(false)}
        className="rounded-[10px] border border-[#0F766E] bg-white px-3 py-1.5 font-semibold hover:bg-teal-50">
        Switch off
      </button>
    </div>
  );
}

/* ---------------- ConsentBlock (3.3 / SCR-S10) ---------------- */
export function ConsentBlock({ consent, guardianConsent, onConsent, onGuardianConsent, onWithdraw }: {
  consent: boolean;
  guardianConsent?: boolean;
  onConsent: (v: boolean) => void;
  onGuardianConsent?: (v: boolean) => void;
  onWithdraw?: () => void;
}) {
  return (
    <fieldset className="space-y-3 rounded-2xl border border-teal-200 bg-[#F0FDFA] p-5">
      <legend className="flex items-center gap-2 px-1 font-bold text-[#0B1F4B]">
        <ShieldCheck className="h-5 w-5 text-[#0F766E]" aria-hidden /> Your consent
      </legend>
      <p className="text-sm text-[#475569]">
        This is a screening tool, not a diagnosis. Your answers stay private:
        teachers and other students never see them, and you can withdraw consent
        and delete this data at any time in Settings.
      </p>
      <label className="flex items-start gap-2 text-sm text-[#0B1F4B]">
        <input type="checkbox" checked={consent} onChange={(e) => onConsent(e.target.checked)}
          className="mt-0.5 h-4 w-4 accent-[#0F766E]" />
        I agree to take part and understand how my data is used.
      </label>
      {onGuardianConsent && (
        <label className="flex items-start gap-2 text-sm text-[#0B1F4B]">
          <input type="checkbox" checked={!!guardianConsent}
            onChange={(e) => onGuardianConsent(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-[#0F766E]" />
          A parent or guardian has agreed (required if I am under 18).
        </label>
      )}
      {onWithdraw && (
        <button type="button" onClick={onWithdraw}
          className="text-sm font-semibold text-[#0F766E] underline">
          Withdraw consent
        </button>
      )}
    </fieldset>
  );
}

/* ---------------- CitationChip (3.3) ---------------- */
export function CitationChip({ citation, index }: { citation: Citation; index?: number }) {
  const [open, setOpen] = useState(false);
  const label = citation.title ?? citation.document_id ?? "Source";
  return (
    <span className="inline-block align-baseline">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className="inline-flex items-center gap-1 rounded-full bg-[#DBEAFE] px-2.5 py-0.5 text-xs font-semibold text-[#1D4ED8] hover:bg-[#EFF6FF]">
        <BookOpen className="h-3.5 w-3.5" aria-hidden />
        {index != null ? `[${index + 1}] ` : ""}{label}
        {citation.page != null ? ` · p.${citation.page}` : ""}
      </button>
      {open && citation.snippet && (
        <span className="mt-1 block max-w-md rounded-xl border border-[#DBEAFE] bg-white p-3 text-xs text-[#475569]">
          {citation.snippet}
        </span>
      )}
    </span>
  );
}

/* ---------------- MatchCard (3.3) ---------------- */
export function MatchCard({ title, provider, pricePkr, matchPercent, reason, href, actionLabel = "View" }: {
  title: string; provider?: string; pricePkr?: number | null;
  matchPercent?: number | null; reason?: string; href: string; actionLabel?: string;
}) {
  return (
    <article className="flex flex-col rounded-2xl border border-[#DBEAFE] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,.06),0_8px_24px_rgba(37,99,235,.08)]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-bold text-[#0B1F4B]">{title}</h3>
          {provider && <p className="truncate text-sm text-[#475569]">{provider}</p>}
        </div>
        {matchPercent != null && (
          <span className="shrink-0 rounded-full bg-green-50 px-2.5 py-1 text-sm font-extrabold text-[#16A34A]"
            aria-label={`${Math.round(matchPercent)} percent match`}>
            {Math.round(matchPercent)}% match
          </span>
        )}
      </div>
      {reason && <p className="mt-2 text-sm text-[#475569]">Because {reason}</p>}
      <div className="mt-4 flex items-end justify-between border-t border-[#EFF6FF] pt-3">
        <p className="text-sm text-[#475569]">
          {pricePkr != null ? <strong className="text-[#0B1F4B]">{pkr(pricePkr)}</strong> : "Price on request"}
        </p>
        <Link href={href}
          className="rounded-[10px] bg-[#2563EB] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#1D4ED8]">
          {actionLabel}
        </Link>
      </div>
    </article>
  );
}

/* ---------------- Stepper / Skeleton / XPBar (3.3) ---------------- */
export function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <nav aria-label="Progress">
      <p className="sr-only">Step {current + 1} of {steps.length}: {steps[current]}</p>
      <ol className="flex flex-wrap gap-2" aria-hidden>
        {steps.map((s, i) => (
          <li key={s} className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
            i === current ? "bg-[#2563EB] text-white"
              : i < current ? "bg-[#DBEAFE] text-[#1D4ED8]" : "bg-[#EFF6FF] text-[#475569]"}`}>
            {i < current ? <Check className="h-3.5 w-3.5" /> : <span>{i + 1}</span>} {s}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function Skeleton({ rows = 3, label = "Loading…" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-label={label} className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-16 animate-pulse rounded-2xl bg-[#DBEAFE]/60" />
      ))}
    </div>
  );
}

export function XPBar({ xp, nextLevelXp, level }: { xp: number; nextLevelXp?: number; level?: number }) {
  const pct = nextLevelXp ? Math.min(100, Math.round((xp / nextLevelXp) * 100)) : 0;
  return (
    <div>
      <p className="mb-1 flex justify-between text-xs font-medium text-[#475569]">
        <span>{level != null ? `Level ${level} · ` : ""}{xp} XP</span>
        {nextLevelXp != null && <span>{Math.max(0, nextLevelXp - xp)} XP to next level</span>}
      </p>
      <div className="h-2.5 overflow-hidden rounded-full bg-[#EFF6FF]" role="progressbar"
        aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="XP progress">
        <div className="h-full rounded-full bg-[#2563EB] transition-all" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
