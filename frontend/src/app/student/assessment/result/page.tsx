"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { RequireRole } from "@/lib/auth";
import { STUDENT_NAV, RoleShell, SectionCard } from "@/components/role-shell";
import { EmptyState } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";
interface Result {
  score?: number; percent?: number; skill_level?: string; level?: string;
  strong_areas?: string[]; weak_areas?: string[]; focus_areas?: string[];
  summary?: string;
}
function Inner() {
  const q = useQuery({ queryKey: ["assessment-result"], retry: false,
    queryFn: () => api<Result>("/assessment/result") });
  const d = q.data;
  const areas = (label: string, list?: string[]) => list?.length ? (
    <div><h3 className="font-semibold text-[#0B1F4B]">{label}</h3>
      <ul className="mt-1 list-disc pl-5 text-sm text-[#475569]">
        {list.map((a) => <li key={a}>{a}</li>)}</ul></div>) : null;
  return (
    <RoleShell role="STUDENT" title="Assessment result"
      subtitle="Your score, skill level and where to focus next." nav={STUDENT_NAV}>
      <SectionCard title="Latest result">
        {q.isLoading && <Skeleton rows={2} label="Loading your result…" />}
        {q.isError && <EmptyState title="No result yet"
          body="Take the adaptive assessment first — your result and focus areas will appear here." />}
        {d && (
          <div className="space-y-4">
            <p className="text-3xl font-extrabold text-[#0B1F4B]">
              {d.percent ?? d.score ?? "—"}{d.percent != null || d.score != null ? "%" : ""}
              {(d.skill_level ?? d.level) && (
                <span className="ml-3 align-middle text-base font-semibold text-[#2563EB]">
                  {d.skill_level ?? d.level}</span>)}
            </p>
            {d.summary && <p className="text-sm text-[#475569]">{d.summary}</p>}
            <div className="grid gap-4 sm:grid-cols-3">
              {areas("Strong areas", d.strong_areas)}
              {areas("Weak areas", d.weak_areas)}
              {areas("Areas to focus on", d.focus_areas)}
            </div>
            <Link href="/student/recommendations"
              className="inline-block rounded-[10px] bg-[#2563EB] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1D4ED8]">
              See recommendations
            </Link>
          </div>)}
      </SectionCard>
    </RoleShell>
  );
}
export default function Page() {
  return <RequireRole roles={["STUDENT"]}><Inner /></RequireRole>;
}
