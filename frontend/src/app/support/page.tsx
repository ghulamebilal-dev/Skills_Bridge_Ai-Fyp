"use client";
import Link from "next/link";
import { Heart, LifeBuoy, Mail, ShieldCheck } from "lucide-react";
import { RequireRole } from "@/lib/auth";
import { Card, PageShell } from "@/components/account-form";

const LINKS = [
  {
    icon: Heart, title: "Wellbeing support", href: "/wellbeing",
    body: "Consent-based screenings and sessions with verified psychologists.",
  },
  {
    icon: Mail, title: "Contact us", href: "/contact",
    body: "Send the team a message about your account, bookings or verification.",
  },
  {
    icon: LifeBuoy, title: "How it works & FAQ", href: "/#faq",
    body: "Answers about roles, verification, pricing and AI features.",
  },
  {
    icon: ShieldCheck, title: "Privacy & terms", href: "/privacy",
    body: "How your data is handled, including wellbeing consent.",
  },
];

export default function SupportPage() {
  return (
    <RequireRole roles={["STUDENT", "TEACHER", "PSYCHOLOGIST", "RESEARCHER", "ADMIN"]}>
      <PageShell title="Support" subtitle="Help with your account, learning and wellbeing.">
        <div className="grid gap-5 sm:grid-cols-2">
          {LINKS.map((l) => (
            <Link key={l.href + l.title} href={l.href}
              className="rounded-3xl border border-[#DCE8F7] bg-white p-6 shadow-sm transition hover:shadow-md">
              <l.icon className="h-7 w-7 text-[#0B5ED7]" aria-hidden />
              <h2 className="mt-3 font-bold text-[#0A2540]">{l.title}</h2>
              <p className="mt-1 text-sm text-[#5B7290]">{l.body}</p>
            </Link>
          ))}
        </div>
        <div className="mt-6">
          <Card title="If you are in crisis">
            <p className="text-sm text-[#5B7290]">
              SkillBridge AI is not an emergency service. If you or someone near you is in
              immediate danger, contact your local emergency services or go to the nearest
              hospital emergency department. If you can, tell a trusted person nearby and
              stay with them until help arrives. For ongoing support, our{" "}
              <Link href="/wellbeing" className="font-semibold text-[#0B5ED7] hover:underline">wellbeing section</Link>{" "}
              connects you with verified psychologists.
            </p>
          </Card>
        </div>
      </PageShell>
    </RequireRole>
  );
}
