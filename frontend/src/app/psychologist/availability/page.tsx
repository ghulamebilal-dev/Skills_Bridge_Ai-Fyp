"use client";
import { RoleShell, SectionCard } from "@/components/role-shell";
import { AvailabilityEditor } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="PSYCHOLOGIST" title="Availability"
      subtitle="Your weekly consultation slots. Students book inside these times.">
      <SectionCard title="Weekly availability"
        subtitle="Add, edit or remove slots, then save. Times use your profile timezone.">
        <AvailabilityEditor />
      </SectionCard>
    </RoleShell>
  );
}
