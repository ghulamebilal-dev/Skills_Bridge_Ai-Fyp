"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, FlaskConical } from "lucide-react";
import { api } from "@/lib/api";
import { EmptyNote, outlineLinkCls, RoleShell, SectionCard } from "@/components/role-shell";
import { ErrorState, Spinner, StatusBadge } from "@/components/ui";

interface Resource { id: string; title?: string | null; status?: string }

function Inner() {
  const q = useQuery({
    queryKey: ["researcher-dashboard"],
    queryFn: () => api<{ research_resources: Resource[] }>("/researcher/me/dashboard"),
    retry: 1,
  });
  const items = q.data?.research_resources ?? [];
  return (
    <SectionCard title="Research Resources"
      subtitle="Your research projects from the research workspace."
      action={<Link href="/research" className={outlineLinkCls}>
        <FlaskConical className="h-4 w-4" aria-hidden /> Open Research Workspace
      </Link>}>
      {q.isLoading && <Spinner label="Loading your resources…" />}
      {q.isError && (
        <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />)}
      {q.data && items.length === 0 && (
        <EmptyNote>
          No research projects yet. Projects you create in the research
          workspace will be listed here as your resources.
        </EmptyNote>
      )}
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#d7e7fa] bg-[#f7fbff] p-4">
            <span className="flex min-w-0 items-center gap-2 font-semibold text-[#0a2540]">
              <BookOpen className="h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
              <span className="truncate">{r.title ?? "Untitled project"}</span>
            </span>
            {r.status && <StatusBadge status={r.status} />}
          </li>
        ))}
      </ul>
    </SectionCard>
  );
}

export default function Page() {
  return (
    <RoleShell role="RESEARCHER" title="Research Resources"
      subtitle="Papers, projects and resources linked to your mentor profile.">
      <Inner />
    </RoleShell>
  );
}
