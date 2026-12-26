"use client";
/** Phase 05 XP history: the full XP ledger, newest first, paginated. */
import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronLeft, ChevronRight, Sparkles } from "lucide-react";
import { fmtDateTime } from "@/lib/phase02";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { Button, ErrorState, Spinner } from "@/components/ui";
import { fmtXp } from "@/components/phase05";
import { getXpHistory, prettyKey } from "@/lib/phase05";

const PAGE_SIZE = 20;

function Inner() {
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["phase05", "xp-history", page],
    queryFn: () => getXpHistory(page, PAGE_SIZE), retry: 1 });

  if (q.isLoading) return <Spinner label="Loading XP history…" />;
  if (q.isError || !q.data) {
    return <ErrorState
      message={(q.error as Error)?.message ?? "Could not load XP history."}
      onRetry={() => void q.refetch()} />;
  }
  const d = q.data;
  const pages = Math.max(1, Math.ceil(d.total / d.page_size));

  return (
    <div className="space-y-6">
      <Link href="/student/achievements"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0077e6] hover:underline">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to Achievements
      </Link>
      <SectionCard title="XP History"
        subtitle={`${d.total} XP award${d.total === 1 ? "" : "s"} · total ${fmtXp(d.total_xp)}`}>
        {d.items.length === 0 ? (
          <EmptyNote>
            No XP yet. Complete onboarding, a lesson, an assessment or a
            learning-path milestone and every award will be listed here.
          </EmptyNote>
        ) : (
          <>
            <ul className="divide-y divide-[#EFF6FF]">
              {d.items.map((e) => (
                <li key={e.id} className="flex items-center gap-3.5 py-3.5">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]">
                    <Sparkles className="h-5 w-5" aria-hidden />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold text-[#0a2540]">
                      {e.detail || prettyKey(e.action)}</span>
                    <span className="block truncate text-xs text-[#5B7290]">
                      {prettyKey(e.action)}
                      {e.category ? ` · ${e.category}` : ""}
                      {" · "}{fmtDateTime(e.created_at)}
                    </span>
                  </span>
                  <span className={`shrink-0 rounded-full px-3 py-1 text-sm font-extrabold ${
                    e.points >= 0
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-red-100 text-red-800"}`}>
                    {e.points >= 0 ? "+" : ""}{e.points} XP
                  </span>
                </li>
              ))}
            </ul>
            {pages > 1 && (
              <div className="mt-4 flex items-center justify-between gap-3">
                <Button variant="outline" disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}>
                  <ChevronLeft className="h-4 w-4" aria-hidden /> Previous
                </Button>
                <p className="text-sm font-medium text-[#5B7290]">
                  Page {d.page} of {pages}</p>
                <Button variant="outline" disabled={page >= pages}
                  onClick={() => setPage((p) => Math.min(pages, p + 1))}>
                  Next <ChevronRight className="h-4 w-4" aria-hidden />
                </Button>
              </div>
            )}
          </>
        )}
      </SectionCard>
    </div>
  );
}

export default function XpHistoryPage() {
  return (
    <RoleShell role="STUDENT" title="XP History"
      subtitle="Every XP award, with its reason and date.">
      <Inner />
    </RoleShell>
  );
}
