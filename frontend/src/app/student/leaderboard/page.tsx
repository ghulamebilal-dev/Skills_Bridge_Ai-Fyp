"use client";
/** Phase 05 leaderboard: global/weekly/monthly/subject/peers tabs,
 * pagination, private self-rank, and privacy + timezone + notification
 * settings. Only opted-in students are listed publicly. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, EyeOff, Trophy } from "lucide-react";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { Button, ErrorState, Select, Spinner } from "@/components/ui";
import {
  GamificationSettingsCard, LeaderboardTable, RankChange, SegmentedControl,
} from "@/components/phase05";
import {
  getLeaderboard, SUBJECTS, type LeaderboardWindow,
} from "@/lib/phase05";

const PAGE_SIZE = 20;

function Inner() {
  const [window_, setWindow] = useState<LeaderboardWindow>("global");
  const [subject, setSubject] = useState<string>(SUBJECTS[0]);
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["phase05", "leaderboard", window_,
      window_ === "subject" ? subject : "", page],
    queryFn: () => getLeaderboard(window_, {
      subject: window_ === "subject" ? subject : undefined,
      page, pageSize: PAGE_SIZE }),
    retry: 1,
  });
  const switchWindow = (w: LeaderboardWindow) => { setWindow(w); setPage(1); };
  const d = q.data;

  return (
    <div className="space-y-6">
      <SectionCard title="Leaderboard"
        subtitle="Ranked by XP. Only students who opted in are listed publicly."
        action={
          <SegmentedControl label="Leaderboard window" value={window_}
            onChange={switchWindow}
            options={[{ value: "global", label: "Global" },
                      { value: "weekly", label: "Weekly" },
                      { value: "monthly", label: "Monthly" },
                      { value: "subject", label: "Subject" },
                      { value: "peers", label: "Peers" }]} />}>
        {window_ === "subject" && (
          <div className="mb-4 max-w-sm">
            <label className="mb-1 block text-sm font-medium text-[#0F2A44]"
              htmlFor="lb-subject">Subject</label>
            <Select id="lb-subject" value={subject}
              onChange={(e) => { setSubject(e.target.value); setPage(1); }}>
              {SUBJECTS.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </div>
        )}
        {window_ === "peers" && (
          <p className="mb-4 text-sm text-[#5B7290]">
            Peers are students at your academic level.
          </p>
        )}

        {q.isLoading ? <Spinner label="Loading leaderboard…" />
          : q.isError || !d ? (
            <ErrorState
              message={(q.error as Error)?.message ?? "Could not load the leaderboard."}
              onRetry={() => void q.refetch()} />
          ) : (
            <>
              {/* Your rank (always private unless opted in) */}
              <div className="mb-5 flex flex-wrap items-center gap-4 rounded-2xl border border-[#bfe3ff] bg-gradient-to-r from-[#eff8ff] to-white p-4">
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#00c2ff] to-[#0077ff] text-white">
                  <Trophy className="h-6 w-6" aria-hidden />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="font-extrabold text-[#0a2540]">
                    {d.you.rank ? `Your rank: #${d.you.rank}` : "You are not ranked yet"}
                    <span className="ml-2 align-middle">
                      <RankChange change={d.you.rank_change} /></span>
                  </p>
                  <p className="text-sm text-[#5B7290]">
                    {d.you.xp.toLocaleString("en-US")} XP in this window ·{" "}
                    {d.you.opted_in
                      ? "you are visible on the public board"
                      : "private — you are not shown to other students"}
                  </p>
                </div>
                {!d.you.opted_in && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#EFF6FF] px-3 py-1 text-xs font-bold text-[#0077e6]">
                    <EyeOff className="h-3.5 w-3.5" aria-hidden /> Private
                  </span>
                )}
              </div>

              <LeaderboardTable items={d.items} />
              <p className="mt-3 text-xs text-[#5B7290]">{d.note}</p>

              {d.pages > 1 && (
                <div className="mt-4 flex items-center justify-between gap-3">
                  <Button variant="outline" disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}>
                    <ChevronLeft className="h-4 w-4" aria-hidden /> Previous
                  </Button>
                  <p className="text-sm font-medium text-[#5B7290]">
                    Page {d.page} of {d.pages} · {d.total} students</p>
                  <Button variant="outline" disabled={page >= d.pages}
                    onClick={() => setPage((p) => Math.min(d.pages, p + 1))}>
                    Next <ChevronRight className="h-4 w-4" aria-hidden />
                  </Button>
                </div>
              )}
              {d.total === 0 && (
                <div className="mt-4">
                  <EmptyNote>
                    Turn on “Show me on public leaderboards” in the privacy
                    settings below to appear here.
                  </EmptyNote>
                </div>
              )}
            </>
          )}
      </SectionCard>

      <SectionCard title="Privacy & Gamification Settings"
        subtitle="Leaderboard visibility, display name, timezone and notifications">
        <GamificationSettingsCard />
      </SectionCard>
    </div>
  );
}

export default function LeaderboardPage() {
  return (
    <RoleShell role="STUDENT" title="Leaderboard"
      subtitle="See how your XP compares — only if you opt in.">
      <Inner />
    </RoleShell>
  );
}
