import Link from "next/link";

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-14 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">About SkillBridge AI</h1>
      <p className="mt-4 text-[#0F2A44]">SkillBridge AI is an intelligent ecosystem for adaptive
        learning, gamified education and holistic student support, built as a university Final
        Year Project. Phase 1 delivers the production foundation: a verified multi-teacher
        marketplace, structured trial and booking rules, and full administration.</p>
      <p className="mt-4 text-[#0F2A44]">Students from Matric to PhD can discover independent
        teachers, compare services, courses, workshops and seminars with transparent PKR pricing,
        claim up to three free trials with three different teachers, and book sessions that are
        checked against real teacher availability.</p>
      <p className="mt-4 text-[#0F2A44]">Teachers build a professional profile, upload credentials
        for private admin review, publish multiple listings at their own prices, and manage
        availability and booking requests. Psychologists are part of the platform model so later
        phases can add holistic student support on the same foundation.</p>
      <p className="mt-4 text-[#0F2A44]">AI recommendation, assistant and machine-learning modules
        have clean interfaces ready for later phases. Phase 1 makes no claim of trained models —
        the marketplace works completely on its own.</p>
      <Link href="/marketplace" className="mt-8 inline-block rounded-lg bg-[#0B5ED7] px-5 py-2.5 font-semibold text-white hover:bg-[#0A2540]">
        Explore the marketplace</Link>
    </div>
  );
}
