"use client";
/** Phase 05 rewards: profile frames, titles and certificates.
 * Equip frame/title; download unlocked certificates as Markdown. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Lock } from "lucide-react";
import { fmtDate } from "@/lib/phase02";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { Button, ErrorState, Spinner } from "@/components/ui";
import { GamificationIcon } from "@/components/phase05";
import {
  downloadCertificate, equipReward, getRewards, prettyKey,
  type RewardItem,
} from "@/lib/phase05";

function unlockHint(r: RewardItem): string {
  switch (r.unlock_type) {
    case "level": return `Reach Level ${r.unlock_value ?? "?"}`;
    case "path_completed": return "Complete a learning path";
    case "course_completed": return "Complete a course";
    case "badge": return `Earn the ${prettyKey(r.unlock_value ?? "required")} badge`;
    default: return prettyKey(r.unlock_type);
  }
}

function RewardCard({ reward, onEquip, equipping, onDownload, downloading }: {
  reward: RewardItem; onEquip: () => void; equipping: boolean;
  onDownload: () => void; downloading: boolean;
}) {
  const equippable = reward.kind === "FRAME" || reward.kind === "TITLE";
  return (
    <article className={`flex flex-col rounded-2xl border p-5 ${
      reward.unlocked
        ? "border-[#bfe3ff] bg-gradient-to-b from-white to-[#eff8ff]"
        : "border-[#DCE8F7] bg-[#F8FBFF]"}`}>
      <div className="flex items-start justify-between gap-3">
        <span className={`relative flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl text-white ${
          reward.unlocked
            ? "bg-gradient-to-br from-[#00c2ff] to-[#0077ff] shadow-[0_10px_24px_rgba(0,144,255,0.4)]"
            : "bg-gradient-to-br from-slate-300 to-slate-400"}`}>
          <GamificationIcon name={reward.icon} className="h-7 w-7" />
          {!reward.unlocked && (
            <span className="absolute -bottom-1.5 -right-1.5 flex h-6 w-6 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-500">
              <Lock className="h-3.5 w-3.5" aria-hidden />
            </span>
          )}
        </span>
        <span className="rounded-full bg-[#EFF6FF] px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-[#0077e6]">
          {prettyKey(reward.kind.toLowerCase())}
        </span>
      </div>
      <h3 className={`mt-3 font-bold ${reward.unlocked ? "text-[#0a2540]" : "text-[#5B7290]"}`}>
        {reward.name}</h3>
      <p className="mt-0.5 flex-1 text-sm text-[#5B7290]">{reward.description}</p>
      {reward.unlocked ? (
        <p className="mt-2 inline-flex items-center gap-1 text-xs font-bold text-emerald-700">
          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
          Unlocked{reward.awarded_at ? ` ${fmtDate(reward.awarded_at)}` : ""}
          {reward.is_equipped ? " · equipped" : ""}
        </p>
      ) : (
        <p className="mt-2 text-xs font-semibold text-[#5B7290]">
          How to unlock: {unlockHint(reward)}
          {!reward.is_active ? " · coming soon" : ""}
        </p>
      )}
      {reward.verification_id && (
        <p className="mt-1 break-all text-[11px] text-[#5B7290]">
          Verification ID: {reward.verification_id}</p>
      )}
      <div className="mt-4">
        {reward.unlocked && equippable && (
          <Button variant={reward.is_equipped ? "ghost" : "primary"}
            disabled={reward.is_equipped || equipping} onClick={onEquip}
            className="w-full">
            {reward.is_equipped ? "Equipped"
              : equipping ? "Equipping…"
              : `Equip ${reward.kind.toLowerCase()}`}
          </Button>
        )}
        {reward.unlocked && reward.kind === "CERTIFICATE" && (
          <Button disabled={downloading} onClick={onDownload} className="w-full">
            <Download className="h-4 w-4" aria-hidden />
            {downloading ? "Preparing…" : "Download certificate (.md)"}
          </Button>
        )}
        {!reward.unlocked && (
          <Button variant="outline" disabled className="w-full">
            <Lock className="h-4 w-4" aria-hidden /> Locked
          </Button>
        )}
      </div>
    </article>
  );
}

function Inner() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["phase05", "rewards"],
    queryFn: getRewards, retry: 1 });
  const equip = useMutation({
    mutationFn: (id: string) => equipReward(id),
    onMutate: (id) => setBusyId(id),
    onSuccess: () => {
      setStatus("Reward equipped. It now shows on your achievements and leaderboard.");
      void queryClient.invalidateQueries({ queryKey: ["phase05"] });
    },
    onError: (e) => setStatus((e as Error).message),
    onSettled: () => setBusyId(null),
  });
  const download = async (reward: RewardItem) => {
    setBusyId(reward.id);
    try {
      await downloadCertificate(reward);
      setStatus(`Certificate “${reward.name}” downloaded.`);
    } catch (e) {
      setStatus((e as Error).message);
    } finally {
      setBusyId(null);
    }
  };

  if (q.isLoading) return <Spinner label="Loading rewards…" />;
  if (q.isError || !q.data) {
    return <ErrorState
      message={(q.error as Error)?.message ?? "Could not load rewards."}
      onRetry={() => void q.refetch()} />;
  }
  const unlocked = q.data.items.filter((r) => r.unlocked);
  const locked = q.data.items.filter((r) => !r.unlocked);
  const grid = (items: RewardItem[]) => (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {items.map((r) => (
        <RewardCard key={r.id} reward={r}
          onEquip={() => equip.mutate(r.id)} equipping={busyId === r.id}
          onDownload={() => void download(r)} downloading={busyId === r.id} />
      ))}
    </div>
  );

  return (
    <div className="space-y-6">
      {(q.data.equipped.title || q.data.equipped.frame) && (
        <p className="rounded-2xl border border-[#bfe3ff] bg-[#eff8ff] px-4 py-3 text-sm text-[#0a2540]"
          role="status">
          Currently equipped:
          {q.data.equipped.title ? ` title “${q.data.equipped.title.name}”` : ""}
          {q.data.equipped.title && q.data.equipped.frame ? " ·" : ""}
          {q.data.equipped.frame ? ` frame “${q.data.equipped.frame.name}”` : ""}
        </p>
      )}
      {status && (
        <p className="rounded-2xl border border-[#DCE8F7] bg-white px-4 py-3 text-sm font-medium text-[#47617f]"
          role="status">{status}</p>
      )}
      <SectionCard title={`Unlocked Rewards (${unlocked.length})`}
        subtitle="Equip a frame or title, or download your certificates">
        {unlocked.length === 0 ? (
          <EmptyNote>
            No rewards unlocked yet. Reach Level 3 for your first profile
            frame — locked rewards below show how each one unlocks.
          </EmptyNote>
        ) : grid(unlocked)}
      </SectionCard>
      <SectionCard title={`Locked Rewards (${locked.length})`}>
        {locked.length === 0 ? (
          <EmptyNote>Every reward is unlocked. Exceptional work.</EmptyNote>
        ) : grid(locked)}
      </SectionCard>
    </div>
  );
}

export default function RewardsPage() {
  return (
    <RoleShell role="STUDENT" title="Rewards"
      subtitle="Frames, titles and certificates you earn as you level up.">
      <Inner />
    </RoleShell>
  );
}
