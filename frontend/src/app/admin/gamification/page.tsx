"use client";
/** Phase 05 admin gamification: analytics, XP config, levels, badges,
 * challenges and rewards management, plus the XP activity ledger.
 * Every mutation goes through /phase05/admin/* and is audited server-side.
 * Admins cannot grant XP directly — awards come from real student events. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity, Award, ChevronLeft, ChevronRight, Gift, Layers, Pencil,
  Plus, Save, Sparkles, Target, Trophy, Users, X,
} from "lucide-react";
import { fmtDateTime } from "@/lib/phase02";
import {
  EmptyNote, RoleShell, SectionCard, StatCard,
} from "@/components/role-shell";
import { Button, ErrorState, Field, Input, Select, Spinner } from "@/components/ui";
import { BadgeHexagon } from "@/components/phase05";
import {
  adminCreateBadge, adminCreateChallenge, adminCreateLevel,
  adminCreateReward, adminGetActivity, adminGetAnalytics, adminGetBadges,
  adminGetChallenges, adminGetLevels, adminGetRewards, adminGetXpConfig,
  adminPutBadge, adminPutChallenge, adminPutLevel, adminPutReward,
  adminPutXpConfig, BADGE_CONDITIONS, CHALLENGE_METRICS, prettyKey,
  type AdminBadge, type AdminChallenge, type AdminLevel, type AdminReward,
} from "@/lib/phase05";

function Feedback({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="status"
      className="mb-4 rounded-xl border border-[#DCE8F7] bg-[#F5F9FF] px-4 py-2.5 text-sm font-medium text-[#0a2540]">
      {message}</p>
  );
}

const errMsg = (e: unknown) => (e as Error)?.message ?? "Request failed.";

/* -------------------------------------------------------------- analytics */

function AnalyticsSection() {
  const q = useQuery({ queryKey: ["phase05-admin", "analytics"],
    queryFn: adminGetAnalytics, retry: 1 });
  if (q.isLoading) return <Spinner label="Loading gamification analytics…" />;
  if (q.isError || !q.data) {
    return <ErrorState message={errMsg(q.error)}
      onRetry={() => void q.refetch()} />;
  }
  const a = q.data;
  const actions = Object.entries(a.by_action)
    .sort((x, y) => y[1].xp - x[1].xp);
  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total XP Awarded" icon={Sparkles}
          value={a.total_xp_awarded.toLocaleString("en-US")}
          sub={`+${a.xp_7d.toLocaleString("en-US")} in 7 days · +${a.xp_30d.toLocaleString("en-US")} in 30 days`} />
        <StatCard label="Active Students (7d)" icon={Users}
          value={String(a.active_students_7d)}
          sub={`${a.active_students_30d} active in 30 days`} />
        <StatCard label="Badges Awarded" icon={Award}
          value={String(a.badges_awarded)}
          sub={`${a.rewards_awarded} rewards awarded`} />
        <StatCard label="Admin Audit Events" icon={Activity}
          value={String(a.audit_events)} sub="Phase 05 configuration changes" />
      </div>
      <SectionCard title="XP by Action"
        subtitle="Where student XP comes from (ledger totals)">
        {actions.length === 0 ? (
          <EmptyNote>No XP has been awarded yet.</EmptyNote>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[420px] text-left text-sm">
              <thead>
                <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
                  <th className="py-2 pr-3 font-semibold">Action</th>
                  <th className="py-2 pr-3 text-right font-semibold">Events</th>
                  <th className="py-2 text-right font-semibold">XP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFF6FF]">
                {actions.map(([action, v]) => (
                  <tr key={action}>
                    <td className="py-2.5 pr-3 font-semibold text-[#0a2540]">
                      {prettyKey(action)}
                      <span className="block text-xs font-normal text-[#5B7290]">{action}</span>
                    </td>
                    <td className="py-2.5 pr-3 text-right text-[#47617f]">{v.events}</td>
                    <td className="py-2.5 text-right font-bold text-[#0a2540]">
                      {v.xp.toLocaleString("en-US")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </div>
  );
}

/* -------------------------------------------------------------- XP config */

function XpConfigSection() {
  const queryClient = useQueryClient();
  const [edits, setEdits] = useState<Record<string, { points: string; is_active: boolean }>>({});
  const [message, setMessage] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["phase05-admin", "xp-config"],
    queryFn: adminGetXpConfig, retry: 1 });
  const save = useMutation({
    mutationFn: (key: string) => adminPutXpConfig(key, {
      points: Number(edits[key].points), is_active: edits[key].is_active }),
    onSuccess: (row) => {
      setMessage(`Saved ${row.key} = ${row.points} XP (${row.is_active ? "active" : "inactive"}).`);
      void queryClient.invalidateQueries({ queryKey: ["phase05-admin"] });
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  if (q.isLoading) return <Spinner label="Loading XP configuration…" />;
  if (q.isError || !q.data) return <EmptyNote>Could not load XP configuration.</EmptyNote>;
  return (
    <div>
      <Feedback message={message} />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
              <th className="py-2 pr-3 font-semibold">Action</th>
              <th className="py-2 pr-3 font-semibold">Points</th>
              <th className="py-2 pr-3 font-semibold">Active</th>
              <th className="py-2 font-semibold">Save</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EFF6FF]">
            {q.data.items.map((c) => {
              const edit = edits[c.key] ?? { points: String(c.points), is_active: c.is_active };
              const dirty = Number(edit.points) !== c.points || edit.is_active !== c.is_active;
              return (
                <tr key={c.id}>
                  <td className="py-2.5 pr-3">
                    <span className="font-semibold text-[#0a2540]">{c.label}</span>
                    <span className="block text-xs text-[#5B7290]">{c.key}
                      {c.description ? ` · ${c.description}` : ""}</span>
                  </td>
                  <td className="py-2.5 pr-3">
                    <Input type="number" min={0} max={1000} value={edit.points}
                      aria-label={`Points for ${c.key}`} className="!w-24"
                      onChange={(e) => setEdits({ ...edits,
                        [c.key]: { ...edit, points: e.target.value } })} />
                  </td>
                  <td className="py-2.5 pr-3">
                    <input type="checkbox" checked={edit.is_active}
                      aria-label={`Active for ${c.key}`}
                      className="h-5 w-5 accent-[#0077ff]"
                      onChange={(e) => setEdits({ ...edits,
                        [c.key]: { ...edit, is_active: e.target.checked } })} />
                  </td>
                  <td className="py-2.5">
                    <Button variant={dirty ? "primary" : "outline"}
                      disabled={!dirty || save.isPending}
                      onClick={() => save.mutate(c.key)} className="!px-4 !py-2">
                      <Save className="h-4 w-4" aria-hidden /> Save
                    </Button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ----------------------------------------------------------------- levels */

function LevelsSection() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<number, { name: string; min_xp: string; benefits: string; icon: string; is_active: boolean }>>({});
  const [draft, setDraft] = useState({ level: "", name: "", min_xp: "", benefits: "", icon: "star" });
  const q = useQuery({ queryKey: ["phase05-admin", "levels"],
    queryFn: adminGetLevels, retry: 1 });
  const invalidate = () =>
    void queryClient.invalidateQueries({ queryKey: ["phase05-admin"] });
  const save = useMutation({
    mutationFn: (row: AdminLevel) => {
      const e = edits[row.level];
      return adminPutLevel(row.level, { name: e.name, min_xp: Number(e.min_xp),
        benefits: e.benefits, icon: e.icon, is_active: e.is_active });
    },
    onSuccess: (row) => {
      setMessage(`Level ${row.level} saved (threshold ${row.min_xp} XP).`); invalidate();
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  const create = useMutation({
    mutationFn: () => adminCreateLevel({ level: Number(draft.level),
      name: draft.name, min_xp: Number(draft.min_xp),
      benefits: draft.benefits || null, icon: draft.icon || "star" }),
    onSuccess: (row) => {
      setMessage(`Level ${row.level} (${row.name}) created.`);
      setDraft({ level: "", name: "", min_xp: "", benefits: "", icon: "star" });
      invalidate();
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  if (q.isLoading) return <Spinner label="Loading levels…" />;
  if (q.isError || !q.data) return <EmptyNote>Could not load levels.</EmptyNote>;
  return (
    <div>
      <Feedback message={message} />
      <div className="space-y-3">
        {q.data.items.map((row) => {
          const e = edits[row.level] ?? { name: row.name,
            min_xp: String(row.min_xp), benefits: row.benefits ?? "",
            icon: row.icon, is_active: row.is_active };
          const set = (patch: Partial<typeof e>) =>
            setEdits({ ...edits, [row.level]: { ...e, ...patch } });
          return (
            <div key={row.id}
              className="grid items-end gap-3 rounded-2xl border border-[#DCE8F7] bg-[#F8FBFF] p-4 md:grid-cols-[auto_1fr_110px_130px_auto]">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-[#00c2ff] to-[#0077ff] font-extrabold text-white">
                {row.level}</span>
              <Field label="Name">
                <Input value={e.name} onChange={(ev) => set({ name: ev.target.value })} />
              </Field>
              <Field label="Min XP">
                <Input type="number" min={0} value={e.min_xp}
                  onChange={(ev) => set({ min_xp: ev.target.value })} />
              </Field>
              <Field label="Icon">
                <Input value={e.icon} onChange={(ev) => set({ icon: ev.target.value })} />
              </Field>
              <div className="flex items-center gap-3">
                <label className="flex items-center gap-1.5 text-sm font-medium text-[#0a2540]">
                  <input type="checkbox" checked={e.is_active}
                    className="h-5 w-5 accent-[#0077ff]"
                    onChange={(ev) => set({ is_active: ev.target.checked })} />
                  Active
                </label>
                <Button disabled={save.isPending} onClick={() => save.mutate(row)}
                  className="!px-4 !py-2">
                  <Save className="h-4 w-4" aria-hidden /> Save
                </Button>
              </div>
              <div className="md:col-span-5">
                <Field label="Benefits">
                  <Input value={e.benefits}
                    onChange={(ev) => set({ benefits: ev.target.value })} />
                </Field>
              </div>
            </div>
          );
        })}
      </div>
      <form className="mt-5 grid items-end gap-3 rounded-2xl border border-dashed border-[#bfe3ff] p-4 md:grid-cols-[90px_1fr_110px_130px_auto]"
        onSubmit={(ev) => { ev.preventDefault(); create.mutate(); }}>
        <Field label="Level">
          <Input type="number" min={1} required value={draft.level}
            onChange={(e) => setDraft({ ...draft, level: e.target.value })} />
        </Field>
        <Field label="Name">
          <Input required value={draft.name}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
        </Field>
        <Field label="Min XP">
          <Input type="number" min={0} required value={draft.min_xp}
            onChange={(e) => setDraft({ ...draft, min_xp: e.target.value })} />
        </Field>
        <Field label="Icon">
          <Input value={draft.icon}
            onChange={(e) => setDraft({ ...draft, icon: e.target.value })} />
        </Field>
        <Button type="submit" disabled={create.isPending} className="!px-4">
          <Plus className="h-4 w-4" aria-hidden /> Add level
        </Button>
        <div className="md:col-span-5">
          <Field label="Benefits">
            <Input value={draft.benefits}
              onChange={(e) => setDraft({ ...draft, benefits: e.target.value })} />
          </Field>
        </div>
      </form>
      <p className="mt-2 text-xs text-[#5B7290]">
        Thresholds must strictly increase with level and Level 1 must stay at 0 XP.
      </p>
    </div>
  );
}

/* ----------------------------------------------------------------- badges */

const blankBadge = { code: "", name: "", description: "", icon: "award",
  category: "general", condition_type: "total_xp",
  condition_threshold: "100", is_active: true };

function BadgesSection() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [editing, setEditing] = useState<AdminBadge | null>(null);
  const [form, setForm] = useState(blankBadge);
  const q = useQuery({ queryKey: ["phase05-admin", "badges"],
    queryFn: adminGetBadges, retry: 1 });
  const invalidate = () =>
    void queryClient.invalidateQueries({ queryKey: ["phase05-admin"] });
  const submit = useMutation({
    mutationFn: () => {
      const body = { name: form.name, description: form.description,
        icon: form.icon, category: form.category,
        condition_type: form.condition_type,
        condition_threshold: Number(form.condition_threshold),
        is_active: form.is_active };
      return editing ? adminPutBadge(editing.id, body)
        : adminCreateBadge({ ...body, code: form.code });
    },
    onSuccess: (row) => {
      setMessage(editing ? `Badge “${row.name}” updated.`
        : `Badge “${row.name}” created.`);
      setEditing(null); setForm(blankBadge); invalidate();
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  if (q.isLoading) return <Spinner label="Loading badges…" />;
  if (q.isError || !q.data) return <EmptyNote>Could not load badges.</EmptyNote>;
  const startEdit = (b: AdminBadge) => {
    setEditing(b);
    setForm({ code: b.code, name: b.name, description: b.description,
      icon: b.icon, category: b.category,
      condition_type: b.condition_type ?? "total_xp",
      condition_threshold: String(b.condition_threshold),
      is_active: b.is_active });
  };
  return (
    <div>
      <Feedback message={message} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {q.data.items.map((b) => (
          <article key={b.id}
            className="flex items-center gap-3.5 rounded-2xl border border-[#DCE8F7] bg-white p-3.5">
            <BadgeHexagon icon={b.icon} category={b.category}
              earned={b.is_active} name={b.name} size={52} />
            <div className="min-w-0 flex-1">
              <p className="truncate font-bold text-[#0a2540]">{b.name}</p>
              <p className="truncate text-xs text-[#5B7290]">
                {b.code} · {prettyKey(b.category)} ·{" "}
                {b.condition_type ?? "no condition"} ≥ {b.condition_threshold}
                {b.is_active ? "" : " · inactive"}</p>
            </div>
            <Button variant="outline" onClick={() => startEdit(b)}
              className="!px-3.5 !py-2" aria-label={`Edit badge ${b.name}`}>
              <Pencil className="h-4 w-4" aria-hidden /> Edit
            </Button>
          </article>
        ))}
      </div>
      <form className="mt-5 rounded-2xl border border-dashed border-[#bfe3ff] p-4"
        onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
        <h3 className="mb-3 flex items-center justify-between font-bold text-[#0a2540]">
          {editing ? `Edit badge: ${editing.name}` : "Create badge"}
          {editing && (
            <button type="button" aria-label="Cancel editing"
              onClick={() => { setEditing(null); setForm(blankBadge); }}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F5F9FF] text-[#47617f]">
              <X className="h-4 w-4" aria-hidden /></button>)}
        </h3>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Code (unique)">
            <Input required disabled={!!editing} value={form.code}
              placeholder="e.g. xp_1000"
              onChange={(e) => setForm({ ...form, code: e.target.value })} />
          </Field>
          <Field label="Name">
            <Input required value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="Icon (Lucide name)">
            <Input value={form.icon}
              onChange={(e) => setForm({ ...form, icon: e.target.value })} />
          </Field>
          <Field label="Category">
            <Input value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })} />
          </Field>
          <Field label="Condition">
            <Select value={form.condition_type}
              onChange={(e) => setForm({ ...form, condition_type: e.target.value })}>
              {BADGE_CONDITIONS.map((c) => (
                <option key={c} value={c}>{prettyKey(c)}</option>))}
            </Select>
          </Field>
          <Field label="Threshold">
            <Input type="number" min={1} required value={form.condition_threshold}
              onChange={(e) => setForm({ ...form, condition_threshold: e.target.value })} />
          </Field>
          <div className="md:col-span-2">
            <Field label="Description">
              <Input required value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </Field>
          </div>
          <label className="flex items-end gap-2 pb-2.5 text-sm font-medium text-[#0a2540]">
            <input type="checkbox" checked={form.is_active}
              className="h-5 w-5 accent-[#0077ff]"
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
            Active
          </label>
        </div>
        <Button type="submit" disabled={submit.isPending} className="mt-4">
          {editing ? <Save className="h-4 w-4" aria-hidden />
            : <Plus className="h-4 w-4" aria-hidden />}
          {submit.isPending ? "Saving…" : editing ? "Save badge" : "Create badge"}
        </Button>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------- challenges */

const blankChallenge = { code: "", title: "", description: "",
  period_type: "DAILY", metric: "learning_activities", target_count: "3",
  reward_xp: "30", difficulty: "EASY", starts_at: "", ends_at: "",
  is_active: true, is_template: true };

function ChallengesSection() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [editing, setEditing] = useState<AdminChallenge | null>(null);
  const [form, setForm] = useState(blankChallenge);
  const q = useQuery({ queryKey: ["phase05-admin", "challenges"],
    queryFn: adminGetChallenges, retry: 1 });
  const invalidate = () =>
    void queryClient.invalidateQueries({ queryKey: ["phase05-admin"] });
  const submit = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {
        title: form.title, description: form.description,
        period_type: form.period_type, metric: form.metric,
        target_count: Number(form.target_count),
        reward_xp: Number(form.reward_xp), difficulty: form.difficulty,
        is_active: form.is_active, is_template: form.is_template,
        starts_at: form.starts_at ? new Date(form.starts_at).toISOString() : null,
        ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : null,
      };
      return editing ? adminPutChallenge(editing.id, body)
        : adminCreateChallenge({ ...body, code: form.code });
    },
    onSuccess: (row) => {
      setMessage(editing ? `Challenge “${row.title}” updated.`
        : `Challenge “${row.title}” created — students will see it on their challenges page.`);
      setEditing(null); setForm(blankChallenge); invalidate();
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  const toggle = useMutation({
    mutationFn: (row: AdminChallenge) =>
      adminPutChallenge(row.id, { is_active: !row.is_active }),
    onSuccess: (row) => {
      setMessage(`Challenge “${row.title}” ${row.is_active ? "activated" : "deactivated"}.`);
      invalidate();
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  if (q.isLoading) return <Spinner label="Loading challenges…" />;
  if (q.isError || !q.data) return <EmptyNote>Could not load challenges.</EmptyNote>;
  const startEdit = (c: AdminChallenge) => {
    setEditing(c);
    setForm({ code: c.code, title: c.title, description: c.description,
      period_type: c.period_type, metric: c.metric,
      target_count: String(c.target_count), reward_xp: String(c.reward_xp),
      difficulty: c.difficulty,
      starts_at: c.starts_at ? c.starts_at.slice(0, 16) : "",
      ends_at: c.ends_at ? c.ends_at.slice(0, 16) : "",
      is_active: c.is_active, is_template: c.is_template });
  };
  return (
    <div>
      <Feedback message={message} />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead>
            <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
              <th className="py-2 pr-3 font-semibold">Challenge</th>
              <th className="py-2 pr-3 font-semibold">Period</th>
              <th className="py-2 pr-3 font-semibold">Metric / Target</th>
              <th className="py-2 pr-3 font-semibold">Reward</th>
              <th className="py-2 pr-3 font-semibold">Difficulty</th>
              <th className="py-2 pr-3 font-semibold">Active</th>
              <th className="py-2 font-semibold">Edit</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EFF6FF]">
            {q.data.items.map((c) => (
              <tr key={c.id} className={c.is_active ? "" : "opacity-60"}>
                <td className="py-2.5 pr-3">
                  <span className="font-semibold text-[#0a2540]">{c.title}</span>
                  <span className="block text-xs text-[#5B7290]">{c.code}</span>
                </td>
                <td className="py-2.5 pr-3 text-[#47617f]">{prettyKey(c.period_type.toLowerCase())}</td>
                <td className="py-2.5 pr-3 text-[#47617f]">
                  {prettyKey(c.metric)} · {c.target_count}</td>
                <td className="py-2.5 pr-3 font-bold text-[#0a2540]">+{c.reward_xp} XP</td>
                <td className="py-2.5 pr-3 text-[#47617f]">{prettyKey(c.difficulty.toLowerCase())}</td>
                <td className="py-2.5 pr-3">
                  <button type="button" disabled={toggle.isPending}
                    onClick={() => toggle.mutate(c)}
                    aria-label={`${c.is_active ? "Deactivate" : "Activate"} ${c.title}`}
                    className={`rounded-full px-3 py-1 text-xs font-bold ${
                      c.is_active ? "bg-emerald-100 text-emerald-800"
                        : "bg-slate-100 text-slate-600"}`}>
                    {c.is_active ? "Active" : "Inactive"}
                  </button>
                </td>
                <td className="py-2.5">
                  <Button variant="outline" onClick={() => startEdit(c)}
                    className="!px-3.5 !py-2" aria-label={`Edit challenge ${c.title}`}>
                    <Pencil className="h-4 w-4" aria-hidden /> Edit
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form className="mt-5 rounded-2xl border border-dashed border-[#bfe3ff] p-4"
        onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
        <h3 className="mb-3 flex items-center justify-between font-bold text-[#0a2540]">
          {editing ? `Edit challenge: ${editing.title}` : "Create challenge"}
          {editing && (
            <button type="button" aria-label="Cancel editing"
              onClick={() => { setEditing(null); setForm(blankChallenge); }}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F5F9FF] text-[#47617f]">
              <X className="h-4 w-4" aria-hidden /></button>)}
        </h3>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Code (unique)">
            <Input required disabled={!!editing} value={form.code}
              placeholder="e.g. daily_focus_45"
              onChange={(e) => setForm({ ...form, code: e.target.value })} />
          </Field>
          <Field label="Title">
            <Input required value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <Field label="Period">
            <Select value={form.period_type}
              onChange={(e) => setForm({ ...form, period_type: e.target.value })}>
              <option value="DAILY">Daily</option>
              <option value="WEEKLY">Weekly</option>
              <option value="ONE_OFF">One-off (special)</option>
            </Select>
          </Field>
          <Field label="Metric">
            <Select value={form.metric}
              onChange={(e) => setForm({ ...form, metric: e.target.value })}>
              {CHALLENGE_METRICS.map((m) => (
                <option key={m} value={m}>{prettyKey(m)}</option>))}
            </Select>
          </Field>
          <Field label="Target count">
            <Input type="number" min={1} required value={form.target_count}
              onChange={(e) => setForm({ ...form, target_count: e.target.value })} />
          </Field>
          <Field label="Reward XP">
            <Input type="number" min={0} max={1000} required value={form.reward_xp}
              onChange={(e) => setForm({ ...form, reward_xp: e.target.value })} />
          </Field>
          <Field label="Difficulty">
            <Select value={form.difficulty}
              onChange={(e) => setForm({ ...form, difficulty: e.target.value })}>
              <option value="EASY">Easy</option>
              <option value="MEDIUM">Medium</option>
              <option value="HARD">Hard</option>
            </Select>
          </Field>
          <Field label="Starts at (optional)">
            <Input type="datetime-local" value={form.starts_at}
              onChange={(e) => setForm({ ...form, starts_at: e.target.value })} />
          </Field>
          <Field label="Ends at (optional)">
            <Input type="datetime-local" value={form.ends_at}
              onChange={(e) => setForm({ ...form, ends_at: e.target.value })} />
          </Field>
          <div className="md:col-span-2">
            <Field label="Description">
              <Input required value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </Field>
          </div>
          <div className="flex items-end gap-5 pb-2.5">
            <label className="flex items-center gap-2 text-sm font-medium text-[#0a2540]">
              <input type="checkbox" checked={form.is_active}
                className="h-5 w-5 accent-[#0077ff]"
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
              Active
            </label>
            <label className="flex items-center gap-2 text-sm font-medium text-[#0a2540]">
              <input type="checkbox" checked={form.is_template}
                className="h-5 w-5 accent-[#0077ff]"
                onChange={(e) => setForm({ ...form, is_template: e.target.checked })} />
              Recurring template
            </label>
          </div>
        </div>
        <Button type="submit" disabled={submit.isPending} className="mt-4">
          {editing ? <Save className="h-4 w-4" aria-hidden />
            : <Plus className="h-4 w-4" aria-hidden />}
          {submit.isPending ? "Saving…" : editing ? "Save challenge" : "Create challenge"}
        </Button>
      </form>
    </div>
  );
}

/* ---------------------------------------------------------------- rewards */

const blankReward = { code: "", name: "", description: "", kind: "FRAME",
  unlock_type: "level", unlock_value: "3", icon: "award", is_active: true };

function RewardsSection() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [editing, setEditing] = useState<AdminReward | null>(null);
  const [form, setForm] = useState(blankReward);
  const q = useQuery({ queryKey: ["phase05-admin", "rewards"],
    queryFn: adminGetRewards, retry: 1 });
  const invalidate = () =>
    void queryClient.invalidateQueries({ queryKey: ["phase05-admin"] });
  const submit = useMutation({
    mutationFn: () => {
      const body = { name: form.name, description: form.description,
        kind: form.kind, unlock_type: form.unlock_type,
        unlock_value: form.unlock_value || null, icon: form.icon,
        is_active: form.is_active };
      return editing ? adminPutReward(editing.id, body)
        : adminCreateReward({ ...body, code: form.code });
    },
    onSuccess: (row) => {
      setMessage(editing ? `Reward “${row.name}” updated.`
        : `Reward “${row.name}” created.`);
      setEditing(null); setForm(blankReward); invalidate();
    },
    onError: (e) => setMessage(errMsg(e)),
  });
  if (q.isLoading) return <Spinner label="Loading rewards…" />;
  if (q.isError || !q.data) return <EmptyNote>Could not load rewards.</EmptyNote>;
  const startEdit = (r: AdminReward) => {
    setEditing(r);
    setForm({ code: r.code, name: r.name, description: r.description,
      kind: r.kind, unlock_type: r.unlock_type,
      unlock_value: r.unlock_value ?? "", icon: r.icon,
      is_active: r.is_active });
  };
  return (
    <div>
      <Feedback message={message} />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[680px] text-left text-sm">
          <thead>
            <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
              <th className="py-2 pr-3 font-semibold">Reward</th>
              <th className="py-2 pr-3 font-semibold">Kind</th>
              <th className="py-2 pr-3 font-semibold">Unlock</th>
              <th className="py-2 pr-3 font-semibold">Active</th>
              <th className="py-2 font-semibold">Edit</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EFF6FF]">
            {q.data.items.map((r) => (
              <tr key={r.id} className={r.is_active ? "" : "opacity-60"}>
                <td className="py-2.5 pr-3">
                  <span className="font-semibold text-[#0a2540]">{r.name}</span>
                  <span className="block text-xs text-[#5B7290]">{r.code}</span>
                </td>
                <td className="py-2.5 pr-3 text-[#47617f]">{prettyKey(r.kind.toLowerCase())}</td>
                <td className="py-2.5 pr-3 text-[#47617f]">
                  {prettyKey(r.unlock_type)}
                  {r.unlock_value ? ` · ${r.unlock_value}` : ""}</td>
                <td className="py-2.5 pr-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                    r.is_active ? "bg-emerald-100 text-emerald-800"
                      : "bg-slate-100 text-slate-600"}`}>
                    {r.is_active ? "Active" : "Inactive"}</span>
                </td>
                <td className="py-2.5">
                  <Button variant="outline" onClick={() => startEdit(r)}
                    className="!px-3.5 !py-2" aria-label={`Edit reward ${r.name}`}>
                    <Pencil className="h-4 w-4" aria-hidden /> Edit
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form className="mt-5 rounded-2xl border border-dashed border-[#bfe3ff] p-4"
        onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
        <h3 className="mb-3 flex items-center justify-between font-bold text-[#0a2540]">
          {editing ? `Edit reward: ${editing.name}` : "Create reward"}
          {editing && (
            <button type="button" aria-label="Cancel editing"
              onClick={() => { setEditing(null); setForm(blankReward); }}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F5F9FF] text-[#47617f]">
              <X className="h-4 w-4" aria-hidden /></button>)}
        </h3>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Code (unique)">
            <Input required disabled={!!editing} value={form.code}
              placeholder="e.g. level6_frame"
              onChange={(e) => setForm({ ...form, code: e.target.value })} />
          </Field>
          <Field label="Name">
            <Input required value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="Kind">
            <Select value={form.kind}
              onChange={(e) => setForm({ ...form, kind: e.target.value })}>
              <option value="FRAME">Profile frame</option>
              <option value="TITLE">Title</option>
              <option value="CERTIFICATE">Certificate</option>
            </Select>
          </Field>
          <Field label="Unlock type">
            <Select value={form.unlock_type}
              onChange={(e) => setForm({ ...form, unlock_type: e.target.value })}>
              <option value="level">Reach level</option>
              <option value="path_completed">Complete learning path</option>
              <option value="course_completed">Complete course</option>
              <option value="badge">Earn badge (code)</option>
            </Select>
          </Field>
          <Field label="Unlock value (level or badge code)">
            <Input value={form.unlock_value}
              onChange={(e) => setForm({ ...form, unlock_value: e.target.value })} />
          </Field>
          <Field label="Icon (Lucide name)">
            <Input value={form.icon}
              onChange={(e) => setForm({ ...form, icon: e.target.value })} />
          </Field>
          <div className="md:col-span-2">
            <Field label="Description">
              <Input required value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </Field>
          </div>
          <label className="flex items-end gap-2 pb-2.5 text-sm font-medium text-[#0a2540]">
            <input type="checkbox" checked={form.is_active}
              className="h-5 w-5 accent-[#0077ff]"
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
            Active
          </label>
        </div>
        <Button type="submit" disabled={submit.isPending} className="mt-4">
          {editing ? <Save className="h-4 w-4" aria-hidden />
            : <Plus className="h-4 w-4" aria-hidden />}
          {submit.isPending ? "Saving…" : editing ? "Save reward" : "Create reward"}
        </Button>
      </form>
    </div>
  );
}

/* --------------------------------------------------------------- activity */

function ActivitySection() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const q = useQuery({
    queryKey: ["phase05-admin", "activity", page, action],
    queryFn: () => adminGetActivity(page, 25, action || undefined), retry: 1 });
  const analytics = useQuery({ queryKey: ["phase05-admin", "analytics"],
    queryFn: adminGetAnalytics, retry: 1 });
  const actions = Object.keys(analytics.data?.by_action ?? {}).sort();
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1;
  return (
    <div>
      <div className="mb-4 max-w-xs">
        <Field label="Filter by action">
          <Select value={action}
            onChange={(e) => { setAction(e.target.value); setPage(1); }}>
            <option value="">All actions</option>
            {actions.map((a) => (
              <option key={a} value={a}>{prettyKey(a)}</option>))}
          </Select>
        </Field>
      </div>
      {q.isLoading ? <Spinner label="Loading XP activity…" />
        : q.isError || !q.data ? <EmptyNote>Could not load XP activity.</EmptyNote>
        : q.data.items.length === 0 ? (
          <EmptyNote>No XP events recorded{action ? " for this action" : ""} yet.</EmptyNote>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead>
                  <tr className="border-b border-[#DCE8F7] text-xs uppercase tracking-wide text-[#5B7290]">
                    <th className="py-2 pr-3 font-semibold">When</th>
                    <th className="py-2 pr-3 font-semibold">Student</th>
                    <th className="py-2 pr-3 font-semibold">Action</th>
                    <th className="py-2 pr-3 font-semibold">Detail</th>
                    <th className="py-2 text-right font-semibold">Points</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFF6FF]">
                  {q.data.items.map((e) => (
                    <tr key={e.id}>
                      <td className="whitespace-nowrap py-2.5 pr-3 text-[#47617f]">
                        {fmtDateTime(e.created_at)}</td>
                      <td className="py-2.5 pr-3 font-mono text-xs text-[#47617f]">
                        {e.student_id.slice(0, 8)}…</td>
                      <td className="py-2.5 pr-3 font-semibold text-[#0a2540]">
                        {prettyKey(e.action)}
                        {e.category && (
                          <span className="block text-xs font-normal text-[#5B7290]">
                            {e.category}</span>)}
                      </td>
                      <td className="py-2.5 pr-3 text-[#47617f]">{e.detail ?? "—"}</td>
                      <td className="py-2.5 text-right font-extrabold text-emerald-700">
                        +{e.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {pages > 1 && (
              <div className="mt-4 flex items-center justify-between gap-3">
                <Button variant="outline" disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}>
                  <ChevronLeft className="h-4 w-4" aria-hidden /> Previous
                </Button>
                <p className="text-sm font-medium text-[#5B7290]">
                  Page {q.data.page} of {pages} · {q.data.total} events</p>
                <Button variant="outline" disabled={page >= pages}
                  onClick={() => setPage((p) => Math.min(pages, p + 1))}>
                  Next <ChevronRight className="h-4 w-4" aria-hidden />
                </Button>
              </div>
            )}
          </>
        )}
    </div>
  );
}

/* -------------------------------------------------------------------- page */

export default function AdminGamificationPage() {
  return (
    <RoleShell role="ADMIN" title="Gamification"
      subtitle="XP, levels, badges, challenges and rewards configuration.">
      <div className="space-y-6">
        <p className="flex items-start gap-2.5 rounded-2xl border border-[#bfe3ff] bg-[#eff8ff] px-4 py-3 text-sm text-[#0a2540]">
          <Trophy className="mt-0.5 h-4.5 w-4.5 shrink-0 text-[#0077e6]" aria-hidden />
          <span>
            XP is awarded only by real student activity — there is no manual
            XP grant. Configuration changes below apply to future awards and
            are recorded in the audit log.
          </span>
        </p>
        <AnalyticsSection />
        <SectionCard title="XP Configuration"
          subtitle="Points awarded per action">
          <XpConfigSection />
        </SectionCard>
        <SectionCard title="Levels"
          subtitle="XP thresholds and benefits">
          <LevelsSection />
        </SectionCard>
        <SectionCard title="Badges"
          subtitle="Badge definitions and award conditions">
          <BadgesSection />
        </SectionCard>
        <SectionCard title="Challenges"
          subtitle="Daily, weekly and one-off challenge definitions">
          <ChallengesSection />
        </SectionCard>
        <SectionCard title="Rewards"
          subtitle="Frames, titles and certificates">
          <RewardsSection />
        </SectionCard>
        <SectionCard title="Recent XP Activity"
          subtitle="Read-only ledger review">
          <ActivitySection />
        </SectionCard>
        <p className="flex items-center gap-2 text-xs text-[#5B7290]">
          <Layers className="h-4 w-4" aria-hidden />
          <Target className="h-4 w-4" aria-hidden />
          <Gift className="h-4 w-4" aria-hidden />
          Changes take effect on each student&apos;s next gamification load.
        </p>
      </div>
    </RoleShell>
  );
}
