"use client";
import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Clock } from "lucide-react";
import { api, LEVELS, levelLabel, pkr, type Service } from "@/lib/api";
import { Badge, EmptyState, ErrorState, Input, Select, Spinner } from "@/components/ui";

export default function ServicesPage() {
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const [level, setLevel] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["services", q, kind, level, maxPrice],
    queryFn: () => {
      const qs = new URLSearchParams({ page_size: "24" });
      if (q) qs.set("q", q);
      if (kind) qs.set("kind", kind);
      if (level) qs.set("level", level);
      if (maxPrice) qs.set("max_price", maxPrice);
      return api<{ items: Service[]; total: number }>(`/marketplace/services?${qs}`);
    },
  });
  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Services, courses, workshops &amp; seminars</h1>
      <p className="mt-1 text-sm text-[#5B7290]">Approved listings from verified teachers, with exact PKR pricing.</p>
      <div className="mt-6 grid gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-4 sm:grid-cols-2 lg:grid-cols-4" role="search">
        <Input placeholder="Search listings…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search listings" />
        <Select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Listing type">
          <option value="">All types</option><option value="SERVICE">Services</option>
          <option value="COURSE">Courses</option><option value="WORKSHOP">Workshops</option>
          <option value="SEMINAR">Seminars</option>
        </Select>
        <Select value={level} onChange={(e) => setLevel(e.target.value)} aria-label="Academic level">
          <option value="">All levels</option>
          {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </Select>
        <Input type="number" min={0} placeholder="Max price (PKR)" value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)} aria-label="Maximum price" />
      </div>
      <div className="mt-6">
        {isLoading && <Spinner label="Loading listings…" />}
        {isError && <ErrorState message={(error as Error).message} onRetry={() => void refetch()} />}
        {data && data.items.length === 0 && (
          <EmptyState title="No listings match" body="Try a different search or clear the filters." />)}
        {data && data.items.length > 0 && (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((s) => (
              <article key={s.id} className="flex flex-col rounded-2xl border border-[#DCE8F7] bg-white p-5 shadow-sm">
                <div className="flex gap-2">
                  <Badge>{s.kind}</Badge>
                  {s.level_code && <Badge tone="grey">{levelLabel(s.level_code)}</Badge>}
                  {s.subject && <Badge tone="grey">{s.subject}</Badge>}
                </div>
                <h2 className="mt-3 font-bold">{s.title}</h2>
                <p className="mt-1 line-clamp-3 text-sm text-[#5B7290]">{s.description}</p>
                <p className="mt-2 text-sm">by <Link href={`/teachers/${s.teacher_id}`}
                  className="font-semibold text-[#0B5ED7] hover:underline">{s.teacher_name}</Link></p>
                <div className="mt-4 flex items-end justify-between border-t border-[#DCE8F7] pt-4">
                  <p><strong className="text-lg">{pkr(s.price_pkr)}</strong>
                    <span className="ml-2 inline-flex items-center gap-1 text-sm text-[#5B7290]">
                      <Clock className="h-4 w-4" aria-hidden />{s.duration_minutes} min</span></p>
                  <Link href={`/teachers/${s.teacher_id}`}
                    className="rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0A2540]">
                    Book</Link>
                </div>
              </article>
            ))}
          </div>)}
      </div>
    </div>
  );
}
