"use client";
import Link from "next/link";
import { Heart, MapPin, Star } from "lucide-react";
import { pkr, levelLabel, type Teacher } from "@/lib/api";

export function Button({ children, variant = "primary", ...props }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "outline" | "ghost" | "danger" }) {
  const styles = {
    primary: "sb-btn-primary text-white",
    outline: "border-[1.5px] border-[#00c2ff]/70 text-[#0077e6] bg-white hover:bg-[#eff8ff]",
    ghost: "text-[#0A2540] hover:bg-[#EFF6FF]",
    danger: "bg-red-700 text-white hover:bg-red-800",
  }[variant];
  return <button {...props} className={`inline-flex items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${props.className ?? ""}`}>{children}</button>;
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`w-full rounded-xl border border-[#c9def7] bg-[#f7fbff] px-3.5 py-2.5 text-sm text-[#0a2540] transition focus:border-[#00c2ff] focus:bg-white focus:outline-none focus:ring-4 focus:ring-cyan-400/20 placeholder:text-[#5B7290] ${props.className ?? ""}`} />;
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`w-full rounded-xl border border-[#c9def7] bg-[#f7fbff] px-3.5 py-2.5 text-sm text-[#0a2540] transition focus:border-[#00c2ff] focus:bg-white focus:outline-none focus:ring-4 focus:ring-cyan-400/20 ${props.className ?? ""}`} />;
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`w-full rounded-xl border border-[#c9def7] bg-[#f7fbff] px-3.5 py-2.5 text-sm text-[#0a2540] transition focus:border-[#00c2ff] focus:bg-white focus:outline-none focus:ring-4 focus:ring-cyan-400/20 ${props.className ?? ""}`} />;
}

export function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-[#0F2A44]">{label}</span>
      {children}
      {error && <span className="mt-1 block text-sm text-red-700" role="alert">{error}</span>}
    </label>
  );
}

export function Badge({ children, tone = "mint" }: { children: React.ReactNode; tone?: "mint" | "amber" | "red" | "grey" }) {
  const styles = {
    mint: "bg-[#EFF6FF] text-[#0A2540]", amber: "bg-amber-100 text-amber-900",
    red: "bg-red-100 text-red-800", grey: "bg-gray-100 text-gray-700",
  }[tone];
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${styles}`}>{children}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const tone = ["VERIFIED", "APPROVED", "CONFIRMED", "COMPLETED", "ACTIVE", "RESOLVED"].includes(status)
    ? "mint" : ["REJECTED", "SUSPENDED", "CANCELLED", "DISABLED"].includes(status) ? "red" : "amber";
  return <Badge tone={tone as "mint" | "red" | "amber"}>{status.replaceAll("_", " ")}</Badge>;
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return <div className="flex items-center gap-3 py-10 text-[#5B7290]" role="status">
    <span className="h-5 w-5 animate-spin rounded-full border-2 border-[#DCE8F7] border-t-[#0B5ED7]" />{label}</div>;
}

export function EmptyState({ title, body }: { title: string; body: string }) {
  return <div className="rounded-2xl border border-dashed border-[#DCE8F7] bg-white p-10 text-center">
    <h3 className="font-semibold text-[#0F2A44]">{title}</h3>
    <p className="mt-1 text-sm text-[#5B7290]">{body}</p></div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-center" role="alert">
    <p className="font-semibold text-red-800">Something went wrong</p>
    <p className="mt-1 text-sm text-red-700">{message}</p>
    {onRetry && <Button variant="outline" className="mt-4" onClick={onRetry}>Try again</Button>}</div>;
}

export function Avatar({ name, url, size = 56 }: { name: string; url?: string | null; size?: number }) {
  const initials = name.split(" ").filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  if (url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={url.startsWith("http") ? url : `${process.env.NEXT_PUBLIC_API_URL?.replace(/\/api\/v1$/, "") ?? "http://localhost:8000"}${url}`}
      alt={name} width={size} height={size} className="rounded-full object-cover" style={{ width: size, height: size }} />;
  }
  return <span aria-hidden className="flex items-center justify-center rounded-full bg-[#0B5ED7] font-bold text-white"
    style={{ width: size, height: size }}>{initials}</span>;
}

export function TeacherCard({ teacher, onFavourite }: { teacher: Teacher; onFavourite?: (t: Teacher) => void }) {
  return (
    <article className="flex flex-col rounded-2xl border border-[#DCE8F7] bg-white p-5 shadow-sm transition hover:shadow-md">
      <div className="flex items-start gap-4">
        <Avatar name={teacher.full_name} url={teacher.avatar_url} />
        <div className="min-w-0 flex-1">
          <Link href={`/teachers/${teacher.id}`} className="font-bold text-[#0F2A44] hover:text-[#0B5ED7]">
            {teacher.full_name}</Link>
          <p className="truncate text-sm text-[#5B7290]">{teacher.headline}</p>
          <p className="mt-1 flex items-center gap-1 text-sm">
            {teacher.rating_count > 0 && <>
              <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden />
              <strong>{teacher.rating_avg.toFixed(1)}</strong>
              <span className="text-[#5B7290]">({teacher.rating_count} reviews)</span>
            </>}
            <span className="text-[#5B7290]">· {teacher.experience_years} yrs exp</span>
          </p>
        </div>
        {onFavourite && (
          <button onClick={() => onFavourite(teacher)} aria-label={teacher.is_favourite ? "Remove from favourites" : "Add to favourites"}
            className="rounded-full p-2 text-[#0B5ED7] hover:bg-[#EFF6FF]">
            <Heart className={`h-5 w-5 ${teacher.is_favourite ? "fill-[#0B5ED7]" : ""}`} />
          </button>
        )}
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {teacher.subjects.map((s) => <Badge key={s}>{s}</Badge>)}
        {teacher.levels.map((l) => <Badge key={l} tone="grey">{levelLabel(l)}</Badge>)}
      </div>
      <p className="mt-3 flex items-center gap-1 text-sm text-[#5B7290]">
        <MapPin className="h-4 w-4" aria-hidden /> {teacher.city ?? "Pakistan"} · {teacher.teaching_mode.replace("_", " ")}
        {teacher.trial_available && <span className="ml-2 font-semibold text-[#0B5ED7]">Free trial</span>}
      </p>
      <div className="mt-4 flex items-end justify-between border-t border-[#DCE8F7] pt-4">
        <p className="text-sm text-[#5B7290]">From<br />
          <strong className="text-lg text-[#0F2A44]">{teacher.min_price_pkr != null ? pkr(teacher.min_price_pkr) : "—"}</strong></p>
        <Link href={`/teachers/${teacher.id}`}
          className="rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0A2540]">
          View profile</Link>
      </div>
    </article>
  );
}
