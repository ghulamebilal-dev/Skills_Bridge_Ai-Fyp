"use client";
import { RoleShell } from "@/components/role-shell";
import { StudentQuizzes } from "@/components/phase06-student";

export default function Page() {
  return (
    <RoleShell role="STUDENT" title="Quizzes" subtitle="Attempts, results and grading status">
      <StudentQuizzes />
    </RoleShell>
  );
}
