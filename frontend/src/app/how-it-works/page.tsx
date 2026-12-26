import Link from "next/link";

const STUDENT_STEPS = [
  ["Create your account", "Register as a student in under a minute."],
  ["Search & compare", "Filter verified teachers by subject, academic level, budget, rating, experience and mode. Favourite the ones you like."],
  ["Claim free trials", "Request up to 3 free trial sessions with 3 different teachers. Rejected or cancelled trials do not use up your allowance."],
  ["Book & learn", "Book a service, course, workshop or seminar at the listed PKR price. The system prevents schedule conflicts for both sides."],
  ["Review", "After a completed session, leave a rating that helps other students."],
];
const TEACHER_STEPS = [
  ["Register as a teacher", "Build your profile with biography, qualifications, subjects, skills, levels and languages."],
  ["Upload credentials", "Degree and certificate documents are stored privately and reviewed only by admins."],
  ["Get verified", "Once approved, your profile becomes publicly visible and bookable."],
  ["Publish listings", "Add services, courses, workshops and seminars, each with its own PKR price and duration. Listings are moderated before going public."],
  ["Manage bookings", "Set weekly availability, confirm or reject trial and booking requests, and track everything from your dashboard."],
];

function Steps({ title, steps }: { title: string; steps: string[][] }) {
  return (
    <section className="rounded-2xl border border-[#DCE8F7] bg-white p-6">
      <h2 className="text-xl font-bold text-[#0A2540]">{title}</h2>
      <ol className="mt-4 space-y-4">
        {steps.map(([head, body], i) => (
          <li key={head} className="flex gap-3">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#0B5ED7] text-sm font-bold text-white">{i + 1}</span>
            <div><h3 className="font-semibold">{head}</h3><p className="text-sm text-[#5B7290]">{body}</p></div>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function HowItWorksPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">How it works</h1>
      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Steps title="For students" steps={STUDENT_STEPS} />
        <Steps title="For teachers" steps={TEACHER_STEPS} />
      </div>
      <Link href="/join" className="mt-8 inline-block rounded-lg bg-[#0B5ED7] px-5 py-2.5 font-semibold text-white hover:bg-[#0A2540]">
        Get started free</Link>
    </div>
  );
}
