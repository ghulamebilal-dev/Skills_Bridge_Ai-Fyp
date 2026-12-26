"use client";
/** Phase 07: the student AI Teaching Assistant (canonical route).
 * /assistant redirects here; assignment pages deep-link here with
 * ?assignment_id=…&course_id=… for guidance mode. */
import { Suspense } from "react";
import { RoleShell } from "@/components/role-shell";
import { StudentAssistant } from "@/components/phase07-student";
import { Spinner } from "@/components/ui";

export default function StudentAssistantPage() {
  return (
    <RoleShell role="STUDENT" title="AI Assistant"
      subtitle="Ask, learn and excel with your AI Teaching Assistant">
      <Suspense fallback={<Spinner label="Loading AI Teaching Assistant…" />}>
        <StudentAssistant />
      </Suspense>
    </RoleShell>
  );
}
