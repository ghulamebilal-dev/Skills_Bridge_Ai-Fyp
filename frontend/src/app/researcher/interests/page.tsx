"use client";
import { useQuery } from "@tanstack/react-query";
import { Atom } from "lucide-react";
import { api } from "@/lib/api";
import type { Phase02Profile } from "@/lib/phase02";
import { EmptyNote, RoleShell, SectionCard } from "@/components/role-shell";
import { ProfileForm } from "@/components/phase02";
import { Spinner } from "@/components/ui";

function Chips() {
  const q = useQuery({
    queryKey: ["phase02-profile"],
    queryFn: () => api<Phase02Profile>("/phase02/profile"),
    retry: 1,
  });
  const interests = Array.isArray(q.data?.research_interests)
    ? (q.data.research_interests as string[]) : [];
  if (q.isLoading) return <Spinner label="Loading your interests…" />;
  if (interests.length === 0) {
    return <EmptyNote>No research interests yet. Add them below so students can find you by topic.</EmptyNote>;
  }
  return (
    <ul className="flex flex-wrap gap-2">
      {interests.map((interest) => (
        <li key={interest}
          className="inline-flex items-center gap-1.5 rounded-full bg-[#eff6ff] px-3.5 py-1.5 text-sm font-semibold text-[#062a6e]">
          <Atom className="h-4 w-4 text-[#0077e6]" aria-hidden /> {interest}
        </li>
      ))}
    </ul>
  );
}

export default function Page() {
  return (
    <RoleShell role="RESEARCHER" title="Research Interests"
      subtitle="Topics students see when they discover your mentor profile.">
      <div className="space-y-6">
        <SectionCard title="Your interests"><Chips /></SectionCard>
        <ProfileForm role="RESEARCHER" showAvatar={false}
          only={["research_interests", "expertise"]} />
      </div>
    </RoleShell>
  );
}
