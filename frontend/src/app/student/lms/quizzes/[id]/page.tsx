"use client";
import { use } from "react";
import { RoleShell } from "@/components/role-shell";
import { QuizPage } from "@/components/phase06-student";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RoleShell role="STUDENT" title="Quiz">
      <QuizPage quizId={id} />
    </RoleShell>
  );
}
