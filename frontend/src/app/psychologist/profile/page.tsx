"use client";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { outlineLinkCls, RoleShell, SectionCard } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="PSYCHOLOGIST" title="My Profile"
      subtitle="Qualifications, specialization, session fee and bio.">
      <div className="space-y-6">
        <ProfileForm role="PSYCHOLOGIST" />
        <SectionCard title="Professional Credentials"
          subtitle="Your license and qualification details used for verification.">
          <Link href="/psychologist/credentials" className={outlineLinkCls}>
            <ShieldCheck className="h-4 w-4" aria-hidden /> View Credentials
          </Link>
        </SectionCard>
      </div>
    </RoleShell>
  );
}
