"use client";
import { Lock } from "lucide-react";
import { RoleShell, SectionCard } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="PSYCHOLOGIST" title="Professional Credentials"
      subtitle="Qualifications and license details for administrator verification.">
      <div className="space-y-6">
        <SectionCard title="Privacy note">
          <p className="flex items-start gap-2.5 text-sm text-[#33507a]">
            <Lock className="mt-0.5 h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
            Your license number and credential details are used only for
            administrator verification. They are never shown to students or
            other users, and changing them may trigger a fresh verification
            review before your profile is bookable again.
          </p>
        </SectionCard>
        <ProfileForm role="PSYCHOLOGIST" showAvatar={false}
          only={["qualifications", "license_number", "specialization", "experience_years"]} />
      </div>
    </RoleShell>
  );
}
