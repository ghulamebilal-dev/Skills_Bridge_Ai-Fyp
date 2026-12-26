"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, LEVELS, pkr, type Teacher } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, EmptyState, ErrorState, Input, Select, Spinner, TeacherCard } from "@/components/ui";

interface Filters {
  q: string; subject: string; level: string; min_price: string; max_price: string;
  min_rating: string; min_experience: string; mode: string; trial_available: string;
  has_availability: string; sort: string;
}

function MarketplaceInner() {
  const params = useSearchParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [compare, setCompare] = useState<Teacher[]>([]);
  const [filters, setFilters] = useState<Filters>({
    q: params.get("q") ?? "", subject: "", level: "", min_price: "", max_price: "",
    min_rating: "", min_experience: "", mode: "", trial_available: "",
    has_availability: "", sort: "rating",
  });
  const [page, setPage] = useState(1);
  const set = (key: keyof Filters) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setFilters((f) => ({ ...f, [key]: e.target.value }));
    setPage(1);
  };

  const meta = useQuery({
    queryKey: ["marketplace-meta"],
    queryFn: () => api<{ subjects: string[] }>("/marketplace/meta"),
  });
  const search = useQuery({
    queryKey: ["teachers", filters, page],
    queryFn: () => {
      const qs = new URLSearchParams({ page_size: "12", page: String(page) });
      Object.entries(filters).forEach(([k, v]) => { if (v) qs.set(k, v); });
      return api<{ items: Teacher[]; total: number }>(`/marketplace/teachers?${qs}`);
    },
  });
  const favourite = useMutation({
    mutationFn: (t: Teacher) => api(`/marketplace/favourites/${t.id}`,
      { method: t.is_favourite ? "DELETE" : "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["teachers"] }),
  });

  const toggleCompare = (t: Teacher) =>
    setCompare((c) => c.some((x) => x.id === t.id) ? c.filter((x) => x.id !== t.id)
      : c.length >= 3 ? c : [...c, t]);

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Teacher marketplace</h1>
      <p className="mt-1 text-sm text-[#5B7290]">Only admin-verified teachers are listed. All filters run on the server.</p>

      <div className="mt-6 grid gap-3 rounded-2xl border border-[#DCE8F7] bg-white p-4 sm:grid-cols-2 lg:grid-cols-4"
        role="search" aria-label="Teacher filters">
        <Input placeholder="Search name, subject or skill…" value={filters.q} onChange={set("q")}
          aria-label="Search" />
        <Select value={filters.subject} onChange={set("subject")} aria-label="Subject">
          <option value="">All subjects</option>
          {(meta.data?.subjects ?? []).map((s) => <option key={s} value={s}>{s}</option>)}
        </Select>
        <Select value={filters.level} onChange={set("level")} aria-label="Academic level">
          <option value="">All levels</option>
          {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </Select>
        <Select value={filters.sort} onChange={set("sort")} aria-label="Sort by">
          <option value="rating">Sort: highest rated</option>
          <option value="price_asc">Sort: price low → high</option>
          <option value="price_desc">Sort: price high → low</option>
          <option value="experience">Sort: most experienced</option>
          <option value="newest">Sort: newest</option>
        </Select>
        <div className="flex gap-3">
          <Input type="number" min={0} placeholder="Min budget (PKR)" value={filters.min_price}
            onChange={set("min_price")} aria-label="Minimum budget in PKR" />
          <Input type="number" min={0} placeholder="Max budget (PKR)" value={filters.max_price}
            onChange={set("max_price")} aria-label="Maximum budget in PKR" />
        </div>
        <Select value={filters.min_rating} onChange={set("min_rating")} aria-label="Minimum rating">
          <option value="">Any rating</option><option value="4">4.0+</option>
          <option value="4.5">4.5+</option><option value="4.8">4.8+</option>
        </Select>
        <Input type="number" min={0} placeholder="Min experience (years)" value={filters.min_experience}
          onChange={set("min_experience")} aria-label="Minimum experience in years" />
        <div className="flex gap-3">
          <Select value={filters.mode} onChange={set("mode")} aria-label="Teaching mode">
            <option value="">Any mode</option><option value="ONLINE">Online</option>
            <option value="IN_PERSON">In person</option><option value="HYBRID">Hybrid</option>
          </Select>
          <Select value={filters.trial_available} onChange={set("trial_available")} aria-label="Free trial">
            <option value="">Trial: any</option><option value="true">Free trial offered</option>
          </Select>
          <Select value={filters.has_availability} onChange={set("has_availability")} aria-label="Availability">
            <option value="">Availability: any</option><option value="true">Has availability</option>
          </Select>
        </div>
      </div>

      {compare.length > 0 && (
        <section className="mt-6 overflow-x-auto rounded-2xl border border-[#0B5ED7] bg-[#F5F9FF] p-4" aria-label="Teacher comparison">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-[#0A2540]">Comparing {compare.length} teacher(s)</h2>
            <Button variant="ghost" onClick={() => setCompare([])}>Clear</Button>
          </div>
          <table className="mt-3 w-full text-left text-sm">
            <thead><tr><th className="py-1 pr-3">Teacher</th><th className="pr-3">Rating</th>
              <th className="pr-3">Experience</th><th className="pr-3">Subjects</th>
              <th className="pr-3">Levels</th><th className="pr-3">From</th><th>Free trial</th></tr></thead>
            <tbody>
              {compare.map((t) => (
                <tr key={t.id} className="border-t border-[#DCE8F7]">
                  <td className="py-2 pr-3 font-semibold">{t.full_name}</td>
                  <td className="pr-3">{t.rating_avg.toFixed(1)} ({t.rating_count})</td>
                  <td className="pr-3">{t.experience_years} years</td>
                  <td className="pr-3">{t.subjects.join(", ")}</td>
                  <td className="pr-3">{t.levels.join(", ")}</td>
                  <td className="pr-3">{t.min_price_pkr != null ? pkr(t.min_price_pkr) : "—"}</td>
                  <td>{t.trial_available ? "Yes" : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <div className="mt-6">
        {search.isLoading && <Spinner label="Searching teachers…" />}
        {search.isError && <ErrorState message={(search.error as Error).message}
          onRetry={() => void search.refetch()} />}
        {search.data && search.data.items.length === 0 && (
          <EmptyState title="No teachers match those filters"
            body="Try widening the budget or clearing a filter." />)}
        {search.data && search.data.items.length > 0 && (
          <>
            <p className="mb-4 text-sm text-[#5B7290]">{search.data.total} verified teacher(s) found.
              Tick “Compare” on up to 3 cards to compare side by side.</p>
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {search.data.items.map((t) => (
                <div key={t.id}>
                  <TeacherCard teacher={t}
                    onFavourite={user?.role === "STUDENT" ? (x) => favourite.mutate(x) : undefined} />
                  <label className="mt-2 flex cursor-pointer items-center gap-2 text-sm text-[#0A2540]">
                    <input type="checkbox" checked={compare.some((x) => x.id === t.id)}
                      onChange={() => toggleCompare(t)} className="h-4 w-4 accent-[#0B5ED7]" />
                    Compare</label>
                </div>
              ))}
            </div>
            {search.data.total > 12 && (
              <nav className="mt-6 flex items-center justify-center gap-3" aria-label="Marketplace pages">
                <Button variant="outline" disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}>Previous</Button>
                <span className="text-sm text-[#5B7290]">
                  Page {page} of {Math.ceil(search.data.total / 12)}</span>
                <Button variant="outline" disabled={page >= Math.ceil(search.data.total / 12)}
                  onClick={() => setPage((p) => p + 1)}>Next</Button>
              </nav>)}
          </>)}
      </div>
    </div>
  );
}

export default function MarketplacePage() {
  return <Suspense fallback={<Spinner label="Loading marketplace…" />}><MarketplaceInner /></Suspense>;
}
