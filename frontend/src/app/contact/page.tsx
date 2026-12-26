"use client";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api } from "@/lib/api";
import { Button, ErrorState, Field, Input, Textarea } from "@/components/ui";

const schema = z.object({
  name: z.string().min(2, "Enter your name"),
  email: z.string().email("Enter a valid email"),
  subject: z.string().min(3, "Enter a subject"),
  body: z.string().min(10, "Please write at least 10 characters"),
});
type FormData = z.infer<typeof schema>;

export default function ContactPage() {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormData>({
    resolver: zodResolver(schema),
  });
  const onSubmit = async (data: FormData) => {
    setError(null);
    try {
      await api("/contact", { method: "POST", body: JSON.stringify(data) });
      setSent(true);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not send message"); }
  };
  return (
    <div className="mx-auto max-w-2xl px-4 py-14">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Contact us</h1>
      <p className="mt-1 text-sm text-[#5B7290]">Questions about trials, verification or bookings? Send a message — admins see it in the dashboard.</p>
      {sent && <p className="mt-4 rounded-xl bg-[#EFF6FF] p-4 text-sm font-medium text-[#0A2540]" role="status">
        Thanks — your message has been received.</p>}
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4 rounded-2xl border border-[#DCE8F7] bg-white p-6" noValidate>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name" error={errors.name?.message}><Input {...register("name")} /></Field>
          <Field label="Email" error={errors.email?.message}><Input type="email" {...register("email")} /></Field>
        </div>
        <Field label="Subject" error={errors.subject?.message}><Input {...register("subject")} /></Field>
        <Field label="Message" error={errors.body?.message}><Textarea rows={5} {...register("body")} /></Field>
        <Button type="submit" disabled={isSubmitting}>{isSubmitting ? "Sending…" : "Send message"}</Button>
      </form>
    </div>
  );
}
