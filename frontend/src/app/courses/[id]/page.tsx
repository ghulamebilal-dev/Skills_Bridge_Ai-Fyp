"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { use, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, levelLabel, pkr } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { downloadFile, type Course } from "@/lib/phase2";
import { Badge, Button, ErrorState, Field, Input, Spinner, StatusBadge } from "@/components/ui";

export default function CourseDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const payment = searchParams.get("payment");
  const paymentReturn = payment === "return";
  const [msg, setMsg] = useState<string | null>(null);
  const [moduleTitle, setModuleTitle] = useState("");
  const [lessonForms, setLessonForms] = useState<Record<string, { title: string; content: string }>>({});
  const checkoutConfig = useQuery({
    queryKey: ["payments/config"],
    queryFn: () => api<{
      sandbox_enabled: boolean; provider: string;
      provider_configured: boolean; mode: string;
    }>("/payments/config"),
  });
  const course = useQuery({
    queryKey: ["course", id, user?.id],
    queryFn: () => api<Course>(`/courses/${id}`),
    refetchInterval: (query) => paymentReturn && !query.state.data?.enrolled
      ? 2000 : false,
  });
  // Derived from the URL + server enrollment state: a return URL never
  // unlocks anything; only the server-confirmed enrollment status does.
  const paymentNotice = payment === "cancelled"
    ? "Checkout was cancelled. No payment was confirmed."
    : paymentReturn
      ? (course.data?.enrolled
          ? "Provider-confirmed payment received. Course access is active."
          : "Returned from checkout. Waiting for server payment confirmation; course content stays locked until then.")
      : null;
  const notice = msg ?? paymentNotice;
  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["course", id] });
  const enroll = useMutation({
    mutationFn: () => api<{ status?: string }>(`/courses/${id}/enroll`, { method: "POST" }),
    onSuccess: (data: { status?: string }) => {
      setMsg(data?.status === "PENDING_PAYMENT"
        ? "Enrolled — complete the payment below to unlock this paid course."
        : "Enrolled. Happy learning!");
      invalidate();
    },
    onError: (e) => setMsg((e as Error).message),
  });
  const checkout = useMutation({
    mutationFn: async () => {
      const options = checkoutConfig.data;
      if (!options) throw new Error("Payment options are still loading.");
      if (!options.sandbox_enabled &&
          (!options.provider_configured || options.provider === "sandbox")) {
        throw new Error("Payment provider is not configured. No payment was attempted.");
      }
      if (!options.sandbox_enabled) {
        const origin = window.location.origin;
        const session = await api<{ checkout_url?: string; status?: string }>("/payments/checkout/session", {
          method: "POST",
          body: JSON.stringify({
            provider: options.provider,
            course_service_id: id,
            success_url: `${origin}/courses/${id}?payment=return`,
            cancel_url: `${origin}/courses/${id}?payment=cancelled`,
          }),
        });
        if (!session.checkout_url) return { redirecting: false };
        window.location.assign(session.checkout_url);
        return { redirecting: true };
      }
      const txn = await api<{ id: string }>("/payments/checkout", {
        method: "POST", body: JSON.stringify({ course_service_id: id }) });
      await api(`/payments/${txn.id}/sandbox-pay`, {
        method: "POST", body: JSON.stringify({ outcome: "success" }) });
      return { redirecting: false };
    },
    onSuccess: ({ redirecting }) => {
      if (!redirecting) {
        setMsg("Sandbox payment simulated — course unlocked. No real money moved.");
        invalidate();
      }
    },
    onError: (e) => setMsg((e as Error).message),
  });
  const complete = useMutation({
    mutationFn: (lessonId: string) =>
      api(`/courses/${id}/lessons/${lessonId}/complete`, { method: "POST" }),
    onSuccess: invalidate, onError: (e) => setMsg((e as Error).message),
  });
  const publishToggle = useMutation({
    mutationFn: (action: "publish" | "unpublish") =>
      api(`/courses/${id}/${action}`, { method: "POST" }),
    onSuccess: () => { setMsg("Course status updated."); invalidate(); },
    onError: (e) => setMsg((e as Error).message),
  });

  if (course.isLoading) return <div className="mx-auto max-w-4xl px-4 py-10"><Spinner /></div>;
  if (course.isError || !course.data) return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <ErrorState message={(course.error as Error)?.message ?? "Course not found"} /></div>);
  const c = course.data;
  const isOwner = !!user && user.id === c.teacher_user_id;

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <div className="flex flex-wrap gap-1.5">
        {c.subject && <Badge>{c.subject}</Badge>}
        {c.level_code && <Badge tone="grey">{levelLabel(c.level_code)}</Badge>}
        <StatusBadge status={c.status} />
      </div>
      <h1 className="mt-3 text-3xl font-extrabold text-[#0A2540]">{c.title}</h1>
      <p className="mt-1 text-sm text-[#5B7290]">by {c.teacher_name} · {c.lessons_count} lessons
        · {c.enrolled_count} enrolled · <strong className="text-[#0F2A44]">{pkr(c.price_pkr)}</strong></p>
      <p className="mt-4 whitespace-pre-wrap text-[#0F2A44]">{c.description}</p>
      {c.progress && (
        <div className="mt-5 rounded-2xl border border-[#DCE8F7] bg-white p-4">
          <p className="font-semibold">Your progress: {c.progress.percent}%</p>
          <div className="mt-2 h-2.5 rounded-full bg-[#EFF6FF]">
            <div className="h-2.5 rounded-full bg-[#0B5ED7]"
              style={{ width: `${c.progress.percent}%` }} /></div>
          <p className="mt-1 text-sm text-[#5B7290]">
            {c.progress.completed_lessons} of {c.progress.total_lessons} lessons completed</p>
        </div>)}
      <div className="mt-5 flex flex-wrap gap-3">
        {!user && <Link href="/login" className="rounded-lg bg-[#0B5ED7] px-4 py-2 text-sm font-semibold text-white">
          Log in to enroll</Link>}
        {user?.role === "STUDENT" && !c.enrolled
          && c.enrollment_status !== "PENDING_PAYMENT" && (
          <Button onClick={() => enroll.mutate()} disabled={enroll.isPending}>Enroll now</Button>)}
        {user?.role === "STUDENT" && c.enrollment_status === "PENDING_PAYMENT" && (
          <Button onClick={() => checkout.mutate()}
            disabled={checkout.isPending || checkoutConfig.isLoading ||
              (!checkoutConfig.data?.sandbox_enabled &&
                !checkoutConfig.data?.provider_configured)}>
            {checkout.isPending ? "Starting checkout…"
              : checkoutConfig.data?.sandbox_enabled
                ? "Complete sandbox payment to unlock"
                : `Continue to ${checkoutConfig.data?.provider ?? "payment"} checkout`}
          </Button>)}
        {isOwner && c.status !== "APPROVED" && (
          <Button onClick={() => publishToggle.mutate("publish")}>Submit for review</Button>)}
        {isOwner && c.status === "APPROVED" && (
          <Button variant="outline" onClick={() => publishToggle.mutate("unpublish")}>Unpublish</Button>)}
      </div>
      {notice && <p className="mt-3 text-sm font-medium text-[#0A2540]" role="status">{notice}</p>}
      {!checkoutConfig.isLoading && !checkoutConfig.data?.sandbox_enabled &&
        !checkoutConfig.data?.provider_configured && c.enrollment_status === "PENDING_PAYMENT" && (
          <p className="mt-3 text-sm text-amber-800" role="status">
            The selected payment provider is not configured. Course content remains locked.
          </p>)}

      <h2 className="mt-10 text-xl font-bold text-[#0A2540]">Course content</h2>
      {(!c.modules || c.modules.length === 0) && (
        <p className="mt-2 text-sm text-[#5B7290]">No modules published yet.</p>)}
      {c.modules?.map((m) => (
        <section key={m.id} className="mt-5 rounded-2xl border border-[#DCE8F7] bg-white p-5">
          <h3 className="font-bold">{m.title}</h3>
          <ul className="mt-3 space-y-4">
            {m.lessons.map((lesson) => (
              <li key={lesson.id} className="border-t border-[#DCE8F7] pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium">{lesson.completed ? "✓ " : ""}{lesson.title}
                    <span className="ml-2 text-xs text-[#5B7290]">{lesson.duration_minutes} min
                      {lesson.is_preview ? " · free preview" : ""}</span></p>
                  {user?.role === "STUDENT" && c.enrolled && !lesson.completed && (
                    <Button variant="outline" onClick={() => complete.mutate(lesson.id)}>
                      Mark complete</Button>)}
                </div>
                {lesson.accessible && lesson.content && (
                  <p className="mt-2 whitespace-pre-wrap text-sm text-[#0F2A44]">{lesson.content}</p>)}
                {!lesson.accessible && (
                  <p className="mt-1 text-sm text-[#5B7290]">
                    {c.enrollment_status === "PENDING_PAYMENT"
                      ? "Complete the payment to access this lesson."
                      : "Enroll to access this lesson."}</p>)}
                {lesson.video_url && lesson.accessible && (
                  <a href={lesson.video_url} target="_blank" rel="noreferrer"
                    className="mt-1 inline-block text-sm font-semibold text-[#0B5ED7] hover:underline">
                    Watch lesson video</a>)}
                {lesson.materials.map((mat) => (
                  <button key={mat.id}
                    onClick={() => void downloadFile(
                      `/courses/materials/${mat.id}/download`, mat.original_filename)
                      .catch((e: Error) => setMsg(e.message))}
                    className="mt-2 block text-sm font-semibold text-[#0B5ED7] hover:underline">
                    Download {mat.title} ({mat.original_filename})</button>))}
                {isOwner && (
                  <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={async (e) => {
                    e.preventDefault();
                    const form = new FormData(e.currentTarget);
                    try {
                      await api(`/courses/${id}/lessons/${lesson.id}/materials`,
                        { method: "POST", body: form });
                      setMsg("Material uploaded."); invalidate();
                    } catch (err) { setMsg((err as Error).message); }
                  }}>
                    <Field label="Material title"><Input name="title" required /></Field>
                    <Field label="File (PDF/image)"><Input name="file" type="file" required
                      accept="application/pdf,image/jpeg,image/png,image/webp" /></Field>
                    <Button type="submit" variant="outline">Upload material</Button>
                  </form>)}
              </li>))}
          </ul>
          {isOwner && (
            <form className="mt-4 grid gap-2 border-t border-[#DCE8F7] pt-4 sm:grid-cols-[1fr_auto]"
              onSubmit={async (e) => {
                e.preventDefault();
                const form = lessonForms[m.id] ?? { title: "", content: "" };
                try {
                  await api(`/courses/${id}/modules/${m.id}/lessons`, {
                    method: "POST", body: JSON.stringify(form) });
                  setMsg("Lesson added."); invalidate();
                } catch (err) { setMsg((err as Error).message); }
              }}>
              <div className="grid gap-2">
                <Input placeholder="New lesson title" required
                  value={lessonForms[m.id]?.title ?? ""}
                  onChange={(e) => setLessonForms((s) => ({ ...s,
                    [m.id]: { title: e.target.value, content: s[m.id]?.content ?? "" } }))} />
                <Input placeholder="Lesson content"
                  value={lessonForms[m.id]?.content ?? ""}
                  onChange={(e) => setLessonForms((s) => ({ ...s,
                    [m.id]: { title: s[m.id]?.title ?? "", content: e.target.value } }))} />
              </div>
              <Button type="submit" variant="outline">Add lesson</Button>
            </form>)}
        </section>))}
      {isOwner && (
        <form className="mt-5 flex flex-wrap items-end gap-2 rounded-2xl border border-[#DCE8F7] bg-white p-5"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await api(`/courses/${id}/modules`, { method: "POST",
                body: JSON.stringify({ title: moduleTitle }) });
              setModuleTitle(""); setMsg("Module added."); invalidate();
            } catch (err) { setMsg((err as Error).message); }
          }}>
          <Field label="New module title">
            <Input value={moduleTitle} onChange={(e) => setModuleTitle(e.target.value)} required /></Field>
          <Button type="submit">Add module</Button>
        </form>)}
    </div>
  );
}
