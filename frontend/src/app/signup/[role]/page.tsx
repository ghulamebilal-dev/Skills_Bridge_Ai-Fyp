"use client";
/** SCR-P03: role-specific sign-up (onboarding stepper). Admin is never public. */
import { use, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Onboarding, type OnboardingRole } from "@/components/onboarding";

const MAP: Record<string, OnboardingRole> = {
  student: "STUDENT", teacher: "TEACHER",
  psychologist: "PSYCHOLOGIST",
};

export default function SignupPage({ params }: { params: Promise<{ role: string }> }) {
  const { role } = use(params);
  const router = useRouter();
  const mapped = MAP[role.toLowerCase()];
  useEffect(() => {
    // Researcher / Mentor uses the Phase 01 registration screen directly.
    if (["researcher", "mentor"].includes(role.toLowerCase())) {
      router.replace("/register?role=RESEARCHER");
    } else if (!mapped) router.replace("/join");
  }, [mapped, role, router]);
  if (!mapped) {
    return <p className="p-10 text-center text-[#475569]" role="status">Choose your role…</p>;
  }
  return <Onboarding role={mapped} />;
}
