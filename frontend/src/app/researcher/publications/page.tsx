"use client";
/** Researcher publications: structured publication records shown on the
 * public researcher profile alongside the Research Workspace. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Plus, Save, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import {
  EmptyNote, RoleShell, SectionCard, outlineLinkCls,
} from "@/components/role-shell";
import {
  Button, ErrorState, Field, Input, Spinner, Textarea,
} from "@/components/ui";
import { Notice } from "@/components/phase02";

interface Publication {
  id: string; researcher_id: string; title: string;
  authors?: string | null; venue?: string | null; year?: number | null;
  doi?: string | null; url?: string | null; abstract?: string | null;
  created_at?: string | null;
}

interface Draft {
  title: string; authors: string; venue: string; year: string;
  doi: string; url: string; abstract: string;
}

const EMPTY: Draft = {
  title: "", authors: "", venue: "", year: "", doi: "", url: "", abstract: "",
};

function toDraft(p: Publication): Draft {
  return {
    title: p.title ?? "", authors: p.authors ?? "", venue: p.venue ?? "",
    year: p.year != null ? String(p.year) : "", doi: p.doi ?? "",
    url: p.url ?? "", abstract: p.abstract ?? "",
  };
}

function payloadOf(d: Draft) {
  const year = d.year.trim();
  return {
    title: d.title.trim(),
    authors: d.authors.trim() || null,
    venue: d.venue.trim() || null,
    year: year ? Number(year) : null,
    doi: d.doi.trim() || null,
    url: d.url.trim() || null,
    abstract: d.abstract.trim() || null,
  };
}

function Inner() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const q = useQuery({
    queryKey: ["researcher-publications"],
    queryFn: () => api<{ items: Publication[] }>("/researcher/me/publications"),
    retry: 1,
  });

  const set = (key: keyof Draft, value: string) =>
    setDraft((d) => ({ ...d, [key]: value }));

  const reset = () => { setEditing(null); setDraft(EMPTY); };

  const save = useMutation({
    mutationFn: () => {
      if (draft.title.trim().length < 2) throw new Error("Enter a publication title.");
      if (draft.url.trim() && !/^https?:\/\//i.test(draft.url.trim())) {
        throw new Error("URL must start with http:// or https://");
      }
      const body = JSON.stringify(payloadOf(draft));
      return editing
        ? api<Publication>(`/researcher/me/publications/${editing}`, { method: "PUT", body })
        : api<Publication>("/researcher/me/publications", { method: "POST", body });
    },
    onSuccess: () => {
      setNotice({ tone: "success",
        text: editing ? "Publication updated." : "Publication added to your profile." });
      reset();
      void qc.invalidateQueries({ queryKey: ["researcher-publications"] });
      void qc.invalidateQueries({ queryKey: ["researchers"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not save the publication." }),
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      api(`/researcher/me/publications/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setNotice({ tone: "success", text: "Publication removed." });
      void qc.invalidateQueries({ queryKey: ["researcher-publications"] });
      void qc.invalidateQueries({ queryKey: ["researchers"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not remove the publication." }),
  });

  const items = q.data?.items ?? [];

  return (
    <div className="space-y-6">
      <SectionCard title={editing ? "Edit publication" : "Add a publication"}
        subtitle="Structured records are shown on your researcher profile and public directory entry.">
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
        <form className="space-y-4"
          onSubmit={(e) => { e.preventDefault(); setNotice(null); save.mutate(); }}>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <Field label="Title">
                <Input value={draft.title} maxLength={300}
                  onChange={(e) => set("title", e.target.value)} required />
              </Field>
            </div>
            <Field label="Authors">
              <Input value={draft.authors} maxLength={500}
                placeholder="e.g. A. Khan, S. Ahmed"
                onChange={(e) => set("authors", e.target.value)} />
            </Field>
            <Field label="Venue / journal">
              <Input value={draft.venue} maxLength={300}
                onChange={(e) => set("venue", e.target.value)} />
            </Field>
            <Field label="Year">
              <Input type="number" min={1900} max={2100} value={draft.year}
                onChange={(e) => set("year", e.target.value)} />
            </Field>
            <Field label="DOI">
              <Input value={draft.doi} maxLength={200}
                onChange={(e) => set("doi", e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field label="URL (https://…)">
                <Input value={draft.url} maxLength={500} placeholder="https://"
                  onChange={(e) => set("url", e.target.value)} />
              </Field>
            </div>
            <div className="sm:col-span-2">
              <Field label="Abstract">
                <Textarea rows={4} value={draft.abstract} maxLength={5000}
                  onChange={(e) => set("abstract", e.target.value)} />
              </Field>
            </div>
          </div>
          <div className="flex flex-wrap gap-3">
            <Button type="submit" disabled={save.isPending}>
              {editing ? <Save className="h-4 w-4" aria-hidden />
                : <Plus className="h-4 w-4" aria-hidden />}
              {save.isPending ? "Saving…" : editing ? "Save changes" : "Add publication"}
            </Button>
            {editing && (
              <Button type="button" variant="outline" onClick={reset}>Cancel</Button>)}
          </div>
        </form>
      </SectionCard>

      <SectionCard title="Your publications"
        subtitle={`${items.length} record${items.length === 1 ? "" : "s"} on your profile.`}>
        {q.isLoading && <Spinner label="Loading publications…" />}
        {q.isError && <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />}
        {q.data && items.length === 0 && (
          <EmptyNote>
            No publications yet. Add journal papers, conference proceedings or
            preprints above to strengthen your researcher profile.
          </EmptyNote>
        )}
        <ul className="space-y-4">
          {items.map((p) => (
            <li key={p.id} className="rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-bold text-[#0a2540]">{p.title}</p>
                  <p className="mt-1 text-sm text-[#47617f]">
                    {[p.authors, p.venue, p.year].filter(Boolean).join(" · ") || "—"}
                  </p>
                  {p.doi && (
                    <p className="mt-1 text-xs text-[#47617f]">DOI: {p.doi}</p>)}
                  {p.abstract && (
                    <p className="mt-2 whitespace-pre-wrap text-sm text-[#33507a]">
                      {p.abstract}</p>)}
                  {p.url && (
                    <a href={p.url} target="_blank" rel="noopener noreferrer"
                      className={`${outlineLinkCls} mt-3 !px-3 !py-1.5 text-xs`}>
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden /> View publication
                    </a>)}
                </div>
                <div className="flex shrink-0 gap-2">
                  <Button type="button" variant="outline" className="!px-3 !py-1.5 text-xs"
                    onClick={() => {
                      setEditing(p.id); setDraft(toDraft(p)); setNotice(null);
                    }}>
                    Edit
                  </Button>
                  <Button type="button" variant="danger" className="!px-3 !py-1.5 text-xs"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(p.id)}>
                    <Trash2 className="h-3.5 w-3.5" aria-hidden /> Remove
                  </Button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      </SectionCard>
    </div>
  );
}

export default function Page() {
  return (
    <RoleShell role="RESEARCHER" title="Publications"
      subtitle="Structured publication records for your researcher profile.">
      <Inner />
    </RoleShell>
  );
}
