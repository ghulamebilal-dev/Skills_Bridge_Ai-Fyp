"use client";
import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, LEVELS, levelLabel, pkr } from "@/lib/api";
import type { Course } from "@/lib/phase2";
import { Badge, EmptyState, ErrorState, Field, Input, Select, Spinner } from "@/components/ui";

export default function CoursesPage() {
  const [q, setQ] = useState("");
  const [level, setLevel] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (level) params.set("level", level);
  if (maxPrice) params.set("max_price", maxPrice);
  const courses = useQuery({
    queryKey: ["courses", q, level, maxPrice],
    queryFn: () => api<{ items: Course[] }>(`/courses?${params.toString()}`),
  });
  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Course catalogue</h1>
      <p className="mt-1 text-sm text-[#5B7290]">
        Structured courses from verified teachers, with modules, lessons and progress tracking.</p>
      <div className="mt-6 grid gap-4 rounded-2xl border border-[#DCE8F7] bg-white p-4 sm:grid-cols-3">
        <Field label="Search"><Input value={q} onChange={(e) => setQ(e.target.value)}
          placeholder="Course title or keyword" /></Field>
        <Field label="Academic level">
          <Select value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="">All levels</option>
            {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </Select></Field>
        <Field label="Max price (PKR)"><Input type="number" min={0} value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)} placeholder="Any" /></Field>
      </div>
      {courses.isLoading && <Spinner label="Loading courses…" />}
      {courses.isError && <div className="mt-6"><ErrorState
        message={(courses.error as Error).message} onRetry={() => void courses.refetch()} /></div>}
      {courses.data && courses.data.items.length === 0 && (
        <div className="mt-6"><EmptyState title="No courses match"
          body="Try a different search or level." /></div>)}
      <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {courses.data?.items.map((c) => (
          <article key={c.id} className="flex flex-col rounded-2xl border border-[#DCE8F7] bg-white p-5 shadow-sm">
            <div className="flex flex-wrap gap-1.5">
              {c.subject && <Badge>{c.subject}</Badge>}
              {c.level_code && <Badge tone="grey">{levelLabel(c.level_code)}</Badge>}
              {c.enrolled && <Badge>Enrolled</Badge>}
            </div>
            <Link href={`/courses/${c.id}`} className="mt-3 font-bold text-[#0F2A44] hover:text-[#0B5ED7]">
              {c.title}</Link>
            <p className="mt-1 line-clamp-3 text-sm text-[#5B7290]">{c.description}</p>
            <p className="mt-2 text-sm text-[#5B7290]">by {c.teacher_name} · {c.lessons_count} lessons
              · {c.enrolled_count} enrolled</p>
            {c.progress && (
              <div className="mt-3" aria-label={`Progress ${c.progress.percent}%`}>
                <div className="h-2 rounded-full bg-[#EFF6FF]">
                  <div className="h-2 rounded-full bg-[#0B5ED7]"
                    style={{ width: `${c.progress.percent}%` }} /></div>
                <p className="mt-1 text-xs text-[#5B7290]">{c.progress.percent}% complete</p>
              </div>)}
            <div className="mt-4 flex items-end justify-between border-t border-[#DCE8F7] pt-4">
              <strong className="text-lg">{pkr(c.price_pkr)}</strong>
              <Link href={`/courses/${c.id}`}
                className="rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0A2540]">
                {c.enrolled ? "Continue" : "View course"}</Link>
            </div>
          </article>))}
      </div>
    </div>
  );
}
