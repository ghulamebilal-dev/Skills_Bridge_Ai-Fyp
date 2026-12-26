"use client";
/** Admin verification: detail view (qualifications / license / publications /
 * credentials), approve, and reject with a required reason. */
import { RoleShell } from "@/components/role-shell";
import { VerificationManager } from "@/components/phase02";

export default function Page() {
  return (
    <RoleShell role="ADMIN" title="Verification Requests"
      subtitle="Approve or reject teacher, psychologist and researcher / mentor profiles.">
      <VerificationManager />
    </RoleShell>
  );
}
