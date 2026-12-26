"use client";
/** Phase 07 teacher AI controls: knowledge documents, course AI
 * instructions, assignment AI policies, aggregate FAQs and usage. */
import { RoleShell, TEACHER_NAV } from "@/components/role-shell";
import { TeacherAiAssistant } from "@/components/phase07-teacher";

export default function ExpertAiAssistantPage() {
  return (
    <RoleShell role="TEACHER" title="AI Assistant" nav={TEACHER_NAV}
      subtitle="Knowledge, instructions and policies for the AI Teaching Assistant in your courses">
      <TeacherAiAssistant />
    </RoleShell>
  );
}
