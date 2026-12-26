"use client";
import { RoleShell } from "@/components/role-shell";
import { TeacherQuizzes } from "@/components/phase06-teacher";

export default function Page() {
  return (
    <RoleShell role="TEACHER" title="Quizzes" subtitle="Create quizzes and grade short answers">
      <TeacherQuizzes />
    </RoleShell>
  );
}
