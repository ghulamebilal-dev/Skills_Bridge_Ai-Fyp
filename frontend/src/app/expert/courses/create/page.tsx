"use client";
/** Create Course: uses the existing teacher service-listing API with
 * kind=COURSE (same path the Phase 01 dashboard used). The listing is
 * submitted for admin moderation; modules/lessons are added afterwards. */
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CheckCircle2, PlusCircle } from "lucide-react";
import { api, LEVELS } from "@/lib/api";
import {
  outlineLinkCls, primaryLinkCls, RoleShell, SectionCard,
} from "@/components/role-shell";
import { Notice } from "@/components/phase02";
import { Button, Field, Input, Select, Textarea } from "@/components/ui";

function Inner() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    title: "", description: "", subject_name: "", level_code: "BS",
    price_pkr: "", duration_minutes: "60", mode: "ONLINE",
  });
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const set = (k: keyof typeof form) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setForm((f) => ({ ...f, [k]: e.target.value }));
  const create = useMutation({
    mutationFn: () => api("/teachers/me/services", {
      method: "POST",
      body: JSON.stringify({
        kind: "COURSE", title: form.title.trim(),
        description: form.description.trim(),
        subject_name: form.subject_name.trim(), level_code: form.level_code,
        price_pkr: Number(form.price_pkr) || 0,
        duration_minutes: Number(form.duration_minutes) || 60, mode: form.mode,
      }),
    }),
    onSuccess: () => {
      setNotice({ tone: "success",
        text: "Course listing submitted for admin moderation. Once approved it appears in My Courses, where you can add modules and lessons." });
      setForm({ title: "", description: "", subject_name: "", level_code: "BS",
        price_pkr: "", duration_minutes: "60", mode: "ONLINE" });
      void queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
      void queryClient.invalidateQueries({ queryKey: ["phase02-dashboard"] });
    },
    onError: (e) => setNotice({ tone: "error",
      text: e instanceof Error ? e.message : "Could not create the course." }),
  });
  const submit = (e: React.FormEvent) => {
    e.preventDefault(); setNotice(null);
    if (form.title.trim().length < 3) {
      setNotice({ tone: "error", text: "Give your course a title (at least 3 characters)." });
      return;
    }
    if (!form.subject_name.trim()) {
      setNotice({ tone: "error", text: "Add the subject this course teaches." });
      return;
    }
    create.mutate();
  };
  return (
    <div className="grid items-start gap-6 lg:grid-cols-3">
      <SectionCard title="Course details"
        subtitle="This creates the public listing. Modules and lessons come next."
        className="lg:col-span-2">
        <form className="space-y-4" onSubmit={submit}>
          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
          <Field label="Course title">
            <Input value={form.title} onChange={set("title")}
              placeholder="e.g. Complete Matric Mathematics" required />
          </Field>
          <Field label="Description">
            <Textarea rows={4} value={form.description} onChange={set("description")}
              placeholder="What will students learn, and who is this course for?" />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Subject">
              <Input value={form.subject_name} onChange={set("subject_name")}
                placeholder="e.g. Mathematics" required />
            </Field>
            <Field label="Academic level">
              <Select value={form.level_code} onChange={set("level_code")}>
                {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
              </Select>
            </Field>
            <Field label="Price (PKR)">
              <Input type="number" min={0} value={form.price_pkr}
                onChange={set("price_pkr")} placeholder="e.g. 5000" />
            </Field>
            <Field label="Typical session length (minutes)">
              <Input type="number" min={5} value={form.duration_minutes}
                onChange={set("duration_minutes")} />
            </Field>
            <Field label="Mode">
              <Select value={form.mode} onChange={set("mode")}>
                <option value="ONLINE">Online</option>
                <option value="IN_PERSON">In person</option>
                <option value="HYBRID">Hybrid</option>
              </Select>
            </Field>
          </div>
          <Button type="submit" disabled={create.isPending}>
            <PlusCircle className="h-4 w-4" aria-hidden />
            {create.isPending ? "Submitting…" : "Create Course"}
          </Button>
        </form>
      </SectionCard>
      <SectionCard title="How it works">
        <ol className="space-y-3 text-sm text-[#33507a]">
          <li className="flex gap-2.5">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
            Submit the listing here. An admin reviews it for quality and accuracy.
          </li>
          <li className="flex gap-2.5">
            <BookOpen className="mt-0.5 h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
            Once approved, open it from My Courses to add modules, lessons and materials.
          </li>
          <li className="flex gap-2.5">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
            Students enrol from the public catalogue. Payments are sandbox-only in this phase.
          </li>
        </ol>
        <div className="mt-5 flex flex-wrap gap-3">
          <Link href="/expert/courses" className={outlineLinkCls}>My Courses</Link>
          <Link href="/expert/profile" className={primaryLinkCls}>Update Profile</Link>
        </div>
      </SectionCard>
    </div>
  );
}

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Create Course"
      subtitle="Publish a new course listing for admin review.">
      <Inner />
    </RoleShell>
  );
}
