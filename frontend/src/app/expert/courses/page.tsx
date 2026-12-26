"use client";
/** My Courses: the teacher's own course listings (existing teacher API),
 * with create + public catalogue links. */
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, PlusCircle } from "lucide-react";
import { api, pkr } from "@/lib/api";
import type { Course } from "@/lib/phase2";
import {
  EmptyNote, outlineLinkCls, primaryLinkCls, RoleShell, SectionCard,
} from "@/components/role-shell";
import { ErrorState, Spinner, StatusBadge } from "@/components/ui";

function Inner() {
  const q = useQuery({
    queryKey: ["teacher-dashboard"],
    queryFn: () => api<{ courses: Course[] }>("/teachers/me/dashboard"),
    retry: 1,
  });
  const courses = q.data?.courses ?? [];
  return (
    <SectionCard title="My Courses"
      subtitle="Your course listings. Open one to manage modules, lessons and materials."
      action={(
        <span className="flex flex-wrap gap-2">
          <Link href="/courses" className={outlineLinkCls}>Public Catalogue</Link>
          <Link href="/expert/courses/create" className={primaryLinkCls}>
            <PlusCircle className="h-4 w-4" aria-hidden /> Create Course
          </Link>
        </span>
      )}>
      {q.isLoading && <Spinner label="Loading your courses…" />}
      {q.isError && (
        <ErrorState message={(q.error as Error).message}
          onRetry={() => void q.refetch()} />)}
      {q.data && courses.length === 0 && (
        <EmptyNote>
          No courses yet. Create your first course listing, then add modules
          and lessons from its page. New listings are reviewed by an admin
          before they appear publicly.
        </EmptyNote>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {courses.map((c) => (
          <Link key={c.id} href={`/courses/${c.id}`}
            className="sb-card sb-card-hover block p-5">
            <p className="flex items-start gap-2 font-bold text-[#0a2540]">
              <BookOpen className="mt-0.5 h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
              <span className="min-w-0">{c.title}</span>
            </p>
            {c.description && (
              <p className="mt-1.5 line-clamp-2 text-sm text-[#47617f]">{c.description}</p>)}
            <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-[#47617f]">
              <StatusBadge status={c.status} />
              <span>{c.lessons_count} lessons · {c.enrolled_count} enrolled · {pkr(c.price_pkr)}</span>
            </p>
            <p className="mt-2 text-sm font-semibold text-[#0077e6]">
              Manage modules, lessons &amp; materials →
            </p>
          </Link>
        ))}
      </div>
    </SectionCard>
  );
}

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="My Courses"
      subtitle="Create, publish and manage your course listings.">
      <Inner />
    </RoleShell>
  );
}
