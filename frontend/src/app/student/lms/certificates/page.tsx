"use client";
import { RoleShell } from "@/components/role-shell";
import { StudentCertificates } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Certificates" subtitle="Download and verify your course certificates">
      <StudentCertificates />
    </RoleShell>
  );
}
