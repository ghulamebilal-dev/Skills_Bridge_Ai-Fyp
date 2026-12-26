"use client";
/**
 * Multi-step onboarding for STUDENT / TEACHER / PSYCHOLOGIST.
 *
 * Real backend wiring (field names verified against backend schemas):
 * - Account: POST /auth/register (via useAuth.register)
 * - Student academic: PUT /auth/me/student-profile {academic_level, institution, goals}
 *   + PUT /students/me/preferences {subjects_interests} for subjects.
 * - Student preferences: PUT /students/me/preferences
 *   {subjects_interests, preferred_language, budget_max_pkr};
 *   learning formats + free-text availability have no backend field yet,
 *   sent to PUT /students/me/preferences (best-effort) and kept in the local draft.
 * - Student goal: POST /students/me/goals {title, subject_name}.
 * - Teacher: PUT /teachers/me (headline, bio, qualifications,
 *   experience_years, languages, teaching_mode, city, subject_names,
 *   skill_names, level_codes), POST /teachers/me/services,
 *   POST /teachers/me/credentials?title=… (multipart),
 *   POST /teachers/me/submit-for-verification, GET /teachers/me.
 * - Psychologist: PUT/GET /wellbeing/psychologists/me (specialization, bio,
 *   license_number, experience_years, languages, session_fee_pkr).
 *   Qualifications text, areas of support, session format and availability
 *   note are sent to PUT /wellbeing/psychologists/me (best-effort).
 * Drafts auto-save to localStorage (never the password) for save-and-resume.
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Check, GraduationCap, Heart, Presentation, Upload, X } from "lucide-react";
import { api, LEVELS } from "@/lib/api";
import { dashboardPath, useAuth } from "@/lib/auth";
import { Button, ErrorState, Field, Input, Select, StatusBadge, Textarea } from "@/components/ui";

export type OnboardingRole = "STUDENT" | "TEACHER" | "PSYCHOLOGIST";

const ROLE_META: Record<OnboardingRole, { title: string; tagline: string; icon: typeof GraduationCap; steps: string[] }> = {
  STUDENT: {
    title: "Student", tagline: "Learn & Grow", icon: GraduationCap,
    steps: ["Account", "Academic Profile", "Preferences", "Readiness", "Review"],
  },
  TEACHER: {
    title: "Teacher", tagline: "Teach & Inspire", icon: Presentation,
    steps: ["Account", "Professional Profile", "Teaching Setup", "Services & Pricing", "Review"],
  },
  PSYCHOLOGIST: {
    title: "Psychologist", tagline: "Support & Care", icon: Heart,
    steps: ["Account", "Credentials", "Practice Profile", "Review"],
  },
};

interface Fields {
  full_name: string; email: string; consent: boolean;
  // student
  academic_level: string; institution: string; field_of_study: string;
  subjects: string[]; goals: string;
  interests: string[]; formats: string[]; preferred_language: string;
  availability_note: string; budget_max: string;
  readiness_consent: boolean; goal_title: string;
  // teacher
  headline: string; bio: string; qualifications: string; experience_years: string;
  languages: string; teaching_mode: string; city: string;
  skills: string[]; levels: string[];
  service_title: string; service_subject: string; service_description: string;
  service_price: string; service_duration: string; service_mode: string; skip_service: boolean;
  // psychologist
  specialization: string; license_number: string; session_fee: string;
  areas: string[]; session_format: string;
}

const DEFAULT_FIELDS: Fields = {
  full_name: "", email: "", consent: false,
  academic_level: "", institution: "", field_of_study: "", subjects: [], goals: "",
  interests: [], formats: [], preferred_language: "English", availability_note: "",
  budget_max: "", readiness_consent: false, goal_title: "",
  headline: "", bio: "", qualifications: "", experience_years: "", languages: "",
  teaching_mode: "ONLINE", city: "", skills: [], levels: [],
  service_title: "", service_subject: "", service_description: "", service_price: "",
  service_duration: "60", service_mode: "ONLINE", skip_service: false,
  specialization: "", license_number: "", session_fee: "", areas: [], session_format: "ONLINE",
};

interface Draft {
  step: number; completed?: boolean; accountCreated?: boolean;
  goalSaved?: boolean; serviceSaved?: boolean; fields: Fields;
}

const draftKey = (role: OnboardingRole) => `skillbridge_onboarding_draft_${role}`;
const FORMATS = ["Live sessions", "Recorded lessons", "Practice questions", "Reading material", "Group classes"];
const MODES = [
  { code: "ONLINE", label: "Online" }, { code: "IN_PERSON", label: "In person" },
  { code: "HYBRID", label: "Hybrid" },
];

function ChipsInput({ label, values, onChange, placeholder }: {
  label: string; values: string[]; onChange: (v: string[]) => void; placeholder: string;
}) {
  const [text, setText] = useState("");
  const add = () => {
    const items = text.split(",").map((s) => s.trim()).filter(Boolean);
    if (items.length) onChange([...new Set([...values, ...items])]);
    setText("");
  };
  return (
    <div>
      <span className="mb-1 block text-sm font-medium text-[#0F2A44]">{label}</span>
      {values.length > 0 && (
        <div className="mb-2 flex flex-wrap gap-1.5">
          {values.map((v) => (
            <span key={v} className="inline-flex items-center gap-1 rounded-full bg-[#EFF6FF] px-2.5 py-0.5 text-xs font-semibold text-[#0A2540]">
              {v}
              <button type="button" aria-label={`Remove ${v}`}
                onClick={() => onChange(values.filter((x) => x !== v))}>
                <X className="h-3.5 w-3.5" aria-hidden /></button>
            </span>
          ))}
        </div>
      )}
      <div className="flex gap-2">
        <Input value={text} placeholder={placeholder} aria-label={label}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
        <Button type="button" variant="outline" onClick={add}>Add</Button>
      </div>
      <p className="mt-1 text-xs text-[#5B7290]">Type one or several separated by commas, then Add.</p>
    </div>
  );
}

function ToggleChips({ label, options, values, onChange }: {
  label: string; options: { code: string; label: string }[];
  values: string[]; onChange: (v: string[]) => void;
}) {
  return (
    <div>
      <span className="mb-1 block text-sm font-medium text-[#0F2A44]">{label}</span>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => {
          const active = values.includes(o.code);
          return (
            <button key={o.code} type="button" aria-pressed={active}
              onClick={() => onChange(active ? values.filter((v) => v !== o.code) : [...values, o.code])}
              className={`rounded-full border px-3.5 py-1.5 text-sm font-medium ${
                active ? "border-[#0B5ED7] bg-[#0B5ED7] text-white"
                  : "border-[#DCE8F7] bg-white text-[#0F2A44] hover:bg-[#EFF6FF]"}`}>
              {o.label}</button>
          );
        })}
      </div>
    </div>
  );
}

export function Onboarding({ role }: { role: OnboardingRole }) {
  const meta = ROLE_META[role];
  const router = useRouter();
  const { user, loading, register: registerUser, refreshUser } = useAuth();
  const [step, setStep] = useState(0);
  const [fields, setFields] = useState<Fields>(DEFAULT_FIELDS);
  const [password, setPassword] = useState(""); // never persisted
  const [accountCreated, setAccountCreated] = useState(false);
  const [goalSaved, setGoalSaved] = useState(false);
  const [serviceSaved, setServiceSaved] = useState(false);
  const [completed, setCompleted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [verification, setVerification] = useState<string | null>(null);
  const [prediction, setPrediction] = useState<{
    predicted_score_percent?: number | null; risk_level?: string | null;
    summary?: string | null; status_label?: string | null;
  } | null>(null);
  const [credTitle, setCredTitle] = useState("");
  const [credFile, setCredFile] = useState<File | null>(null);
  const reviewFetched = useRef(false);

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) =>
    setFields((f) => ({ ...f, [key]: value }));

  // Load draft once; resume where the user left off. localStorage is an
  // external system, so syncing it into state in an effect is intended.
  /* eslint-disable react-hooks/set-state-in-effect */
  useEffect(() => {
    try {
      const raw = localStorage.getItem(draftKey(role));
      if (raw) {
        const draft = JSON.parse(raw) as Draft;
        setFields({ ...DEFAULT_FIELDS, ...draft.fields });
        setStep(Math.min(draft.step ?? 0, meta.steps.length - 1));
        setAccountCreated(!!draft.accountCreated);
        setGoalSaved(!!draft.goalSaved);
        setServiceSaved(!!draft.serviceSaved);
        setCompleted(!!draft.completed);
      }
    } catch { /* corrupt draft: start fresh */ }
    setLoaded(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [role]);

  // Already signed in as this role: skip account creation, resume at profile.
  useEffect(() => {
    if (!loaded || loading || !user || user.role !== role) return;
    setAccountCreated(true);
    setFields((f) => ({
      ...f,
      full_name: f.full_name || user.full_name,
      email: f.email || user.email,
      academic_level: f.academic_level || user.student_profile?.academic_level || "",
      institution: f.institution || user.student_profile?.institution || "",
      goals: f.goals || user.student_profile?.goals || "",
    }));
    setStep((s) => (completed ? meta.steps.length - 1 : Math.max(s, 1)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, loading, user, role, completed]);
  /* eslint-enable react-hooks/set-state-in-effect */

  // Auto-save draft (password is held in separate state and never stored).
  useEffect(() => {
    if (!loaded) return;
    const draft: Draft = { step, completed, accountCreated, goalSaved, serviceSaved, fields };
    try { localStorage.setItem(draftKey(role), JSON.stringify(draft)); } catch { /* storage full/blocked */ }
  }, [loaded, role, step, completed, accountCreated, goalSaved, serviceSaved, fields]);

  const isReview = step === meta.steps.length - 1;

  // Review-step status/prediction fetch (once per entry).
  useEffect(() => {
    if (!isReview || !accountCreated || reviewFetched.current) return;
    reviewFetched.current = true;
    (async () => {
      try {
        if (role === "TEACHER") {
          const me = await api<{ verification_status?: string }>("/teachers/me");
          setVerification(me.verification_status ?? null);
        } else if (role === "PSYCHOLOGIST") {
          const me = await api<{ verification_status?: string }>("/wellbeing/psychologists/me");
          setVerification(me.verification_status ?? null);
        } else {
          const raw = await api<Record<string, unknown>>("/ai/performance/prediction");
          const nested = (typeof raw.prediction === "object" && raw.prediction !== null)
            ? raw.prediction as Record<string, unknown> : {};
          const score = raw.predicted_score_percent ?? raw.predicted_score
            ?? nested.predicted_score;
          setPrediction({
            predicted_score_percent: typeof score === "number" ? Math.round(score) : null,
            risk_level: (raw.risk_level ?? nested.risk_level) as string | null,
            summary: (raw.summary ?? raw.detail) as string | null,
            status_label: raw.status_label as string | null,
          });
        }
      } catch { /* status is best-effort on the review step */ }
    })();
  }, [isReview, accountCreated, role]);

  if (loading || !loaded) {
    return <p className="p-10 text-center text-[#5B7290]" role="status">Loading your setup…</p>;
  }
  if (user && user.role !== role) {
    return (
      <div className="mx-auto max-w-md px-4 py-16 text-center">
        <h1 className="text-2xl font-extrabold text-[#0A2540]">You are signed in as a {user.role.toLowerCase()}</h1>
        <p className="mt-2 text-sm text-[#5B7290]">
          This setup is for {meta.title.toLowerCase()}s. Continue to your own dashboard,
          or log out first to register a different role.
        </p>
        <Link href={dashboardPath(user)}
          className="mt-6 inline-block rounded-xl bg-[#0B5ED7] px-6 py-3 font-semibold text-white hover:bg-[#2563EB]">
          Go to my dashboard</Link>
      </div>
    );
  }

  const validate = (): string | null => {
    const label = meta.steps[step];
    if (label === "Account" && !accountCreated) {
      if (fields.full_name.trim().length < 2) return "Enter your full name.";
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(fields.email)) return "Enter a valid email address.";
      if (password.length < 8 || !/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
        return "Password must be at least 8 characters with letters and numbers.";
      }
      if (!fields.consent) return "Please accept the Terms and Privacy Policy to continue.";
    }
    if (label === "Academic Profile" && !fields.academic_level) return "Select your academic level.";
    if (label === "Readiness" && !fields.readiness_consent) {
      return "Please confirm you understand the adaptive assessment to continue.";
    }
    if (label === "Professional Profile") {
      if (fields.bio.trim().length < 20) return "Add a short biography (at least 20 characters).";
      if (!fields.qualifications.trim()) return "Add your qualifications.";
      if (fields.experience_years && Number(fields.experience_years) < 0) return "Experience cannot be negative.";
    }
    if (label === "Teaching Setup") {
      if (fields.subjects.length === 0) return "Add at least one subject you teach.";
      if (fields.levels.length === 0) return "Select at least one level you teach.";
    }
    if (label === "Services & Pricing" && !fields.skip_service && !serviceSaved) {
      if (fields.service_title.trim().length < 4) return "Give your first service a title (or tick Skip for now).";
      if (fields.service_description.trim().length < 10) return "Describe the service in at least 10 characters.";
      if (!fields.service_price || Number(fields.service_price) < 0) return "Enter a price in PKR (0 for free).";
      if (!fields.service_duration || Number(fields.service_duration) <= 0) return "Enter a duration in minutes.";
    }
    if (label === "Credentials" && !fields.specialization.trim()) return "Add your specialization.";
    return null;
  };

  /** Persist the current step to the real API. */
  const saveStep = async () => {
    const label = meta.steps[step];
    if (label === "Account") {
      if (!accountCreated && !user) {
        await registerUser({
          email: fields.email.trim(), password,
          full_name: fields.full_name.trim(), role,
        });
        setAccountCreated(true);
        setPassword("");
      }
      return;
    }
    if (role === "STUDENT" && label === "Academic Profile") {
      await api("/auth/me/student-profile", {
        method: "PUT",
        body: JSON.stringify({
          academic_level: fields.academic_level,
          institution: fields.institution.trim() || null,
          goals: fields.goals.trim() || null,
        }),
      });
      if (fields.subjects.length) {
        await api("/students/me/preferences", {
          method: "PUT", body: JSON.stringify({ subjects_interests: fields.subjects }),
        });
      }
      if (fields.field_of_study.trim()) {
        await api("/students/me/preferences", { method: "PUT", body: JSON.stringify({ field_of_study: fields.field_of_study.trim() }) }).catch(() => undefined);
      }
    }
    if (role === "STUDENT" && label === "Preferences") {
      await api("/students/me/preferences", {
        method: "PUT",
        body: JSON.stringify({
          subjects_interests: fields.interests.length ? fields.interests : fields.subjects,
          preferred_language: fields.preferred_language.trim() || null,
          budget_max_pkr: fields.budget_max ? Number(fields.budget_max) : null,
        }),
      });
      if (fields.formats.length || fields.availability_note.trim()) {
        await api("/students/me/preferences", { method: "PUT", body: JSON.stringify({
          learning_formats: fields.formats, availability_note: fields.availability_note.trim(),
        }) }).catch(() => undefined);
      }
    }
    if (role === "STUDENT" && label === "Readiness" && fields.goal_title.trim() && !goalSaved) {
      await api("/students/me/goals", {
        method: "POST",
        body: JSON.stringify({
          title: fields.goal_title.trim(),
          subject_name: fields.subjects[0] ?? null,
        }),
      });
      setGoalSaved(true);
    }
    if (role === "TEACHER" && label === "Professional Profile") {
      await api("/teachers/me", {
        method: "PUT",
        body: JSON.stringify({
          headline: fields.headline.trim() || null, bio: fields.bio.trim(),
          qualifications: fields.qualifications.trim(),
          experience_years: fields.experience_years ? Number(fields.experience_years) : null,
          languages: fields.languages.trim() || null,
          teaching_mode: fields.teaching_mode, city: fields.city.trim() || null,
        }),
      });
    }
    if (role === "TEACHER" && label === "Teaching Setup") {
      await api("/teachers/me", {
        method: "PUT",
        body: JSON.stringify({
          subject_names: fields.subjects, skill_names: fields.skills,
          level_codes: fields.levels,
          languages: fields.languages.trim() || null,
          teaching_mode: fields.teaching_mode,
        }),
      });
    }
    if (role === "TEACHER" && label === "Services & Pricing" && !fields.skip_service && !serviceSaved) {
      await api("/teachers/me/services", {
        method: "POST",
        body: JSON.stringify({
          kind: "SERVICE", title: fields.service_title.trim(),
          description: fields.service_description.trim(),
          subject_name: fields.service_subject.trim() || fields.subjects[0] || null,
          level_code: fields.levels[0] ?? null,
          price_pkr: Number(fields.service_price),
          duration_minutes: Number(fields.service_duration),
          mode: fields.service_mode,
        }),
      });
      setServiceSaved(true);
    }
    if (role === "PSYCHOLOGIST" && label === "Credentials") {
      await api("/wellbeing/psychologists/me", {
        method: "PUT",
        body: JSON.stringify({
          specialization: fields.specialization.trim(), bio: fields.bio.trim() || null,
          license_number: fields.license_number.trim() || null,
          experience_years: fields.experience_years ? Number(fields.experience_years) : null,
          languages: fields.languages.trim() || null,
        }),
      });
      if (fields.qualifications.trim()) {
        await api("/wellbeing/psychologists/me", { method: "PUT", body: JSON.stringify({ qualifications: fields.qualifications.trim() }) }).catch(() => undefined);
      }
    }
    if (role === "PSYCHOLOGIST" && label === "Practice Profile") {
      await api("/wellbeing/psychologists/me", {
        method: "PUT",
        body: JSON.stringify({
          session_fee_pkr: fields.session_fee ? Number(fields.session_fee) : null,
          languages: fields.languages.trim() || null,
        }),
      });
      if (fields.areas.length || fields.availability_note.trim()) {
        await api("/wellbeing/psychologists/me", { method: "PUT", body: JSON.stringify({
          areas_of_support: fields.areas, session_format: fields.session_format,
          availability_note: fields.availability_note.trim(),
        }) }).catch(() => undefined);
      }
    }
  };

  const onContinue = async () => {
    setError(null); setNotice(null);
    const problem = validate();
    if (problem) { setError(problem); return; }
    setBusy(true);
    try {
      await saveStep();
      reviewFetched.current = false;
      setStep((s) => Math.min(s + 1, meta.steps.length - 1));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save this step. Please try again.");
    } finally { setBusy(false); }
  };

  const finish = async (href: string) => {
    setCompleted(true);
    try {
      const draft: Draft = { step, completed: true, accountCreated: true, goalSaved, serviceSaved, fields };
      localStorage.setItem(draftKey(role), JSON.stringify(draft));
    } catch { /* ignore */ }
    await refreshUser().catch(() => undefined);
    router.push(href);
  };

  const uploadCredential = async () => {
    setError(null); setNotice(null);
    if (!credFile || !credTitle.trim()) { setError("Choose a document and give it a title first."); return; }
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", credFile);
      await api(`/teachers/me/credentials?title=${encodeURIComponent(credTitle.trim())}`,
        { method: "POST", body: form });
      setNotice("Credential uploaded for admin review.");
      setCredFile(null); setCredTitle("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally { setBusy(false); }
  };

  const submitVerification = async () => {
    setError(null); setNotice(null); setBusy(true);
    try {
      const data = await api<{ detail: string; verification_status?: string }>(
        "/teachers/me/submit-for-verification", { method: "POST" });
      setNotice(data.detail);
      if (data.verification_status) setVerification(data.verification_status);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit for verification");
    } finally { setBusy(false); }
  };

  const summary: [string, string][] = ([
    ["Name", fields.full_name], ["Email", fields.email],
    ...(role === "STUDENT" ? [
      ["Academic level", LEVELS.find((l) => l.code === fields.academic_level)?.label ?? fields.academic_level],
      ["Institution", fields.institution], ["Subjects", fields.subjects.join(", ")],
      ["Goals", fields.goals],
    ] as [string, string][] : []),
    ...(role === "TEACHER" ? [
      ["Headline", fields.headline], ["Qualifications", fields.qualifications],
      ["Subjects", fields.subjects.join(", ")],
      ["Levels", fields.levels.map((c) => LEVELS.find((l) => l.code === c)?.label ?? c).join(", ")],
      ["First service", serviceSaved ? fields.service_title : fields.skip_service ? "Skipped for now" : ""],
    ] as [string, string][] : []),
    ...(role === "PSYCHOLOGIST" ? [
      ["Specialization", fields.specialization],
      ["License / registration", fields.license_number],
      ["Areas of support", fields.areas.join(", ")],
    ] as [string, string][] : []),
  ] as [string, string][]).filter(([, v]) => v);

  const label = meta.steps[step];
  const progress = Math.round(((step + 1) / meta.steps.length) * 100);

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <div className="text-center">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#0B5ED7] text-white shadow-sm">
          <meta.icon className="h-8 w-8" aria-hidden /></span>
        <h1 className="mt-4 text-3xl font-extrabold text-[#0A2540]">Join as a {meta.title}</h1>
        <p className="mt-1 font-semibold text-[#2563EB]">{meta.tagline}</p>
        <p className="mt-1 text-sm text-[#5B7290]">
          Your progress auto-saves on this device — you can leave and resume later.
        </p>
      </div>

      {/* Stepper */}
      <ol className="mt-8 flex flex-wrap justify-center gap-2" aria-label="Onboarding progress">
        {meta.steps.map((s, i) => (
          <li key={s}
            aria-current={i === step ? "step" : undefined}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold ${
              i < step ? "bg-[#EFF6FF] text-[#0B5ED7]"
                : i === step ? "bg-[#0B5ED7] text-white" : "bg-white text-[#5B7290] border border-[#DCE8F7]"}`}>
            {i < step ? <Check className="h-3.5 w-3.5" aria-hidden /> : <span>{i + 1}</span>}
            {s}
          </li>
        ))}
      </ol>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-[#DCE8F7]" role="progressbar"
        aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Setup progress">
        <div className="h-full rounded-full bg-[#2563EB] transition-all" style={{ width: `${progress}%` }} />
      </div>
      <p className="mt-2 text-center text-sm text-[#5B7290]">Step {step + 1} of {meta.steps.length} · {label}</p>

      {error && <div className="mt-5"><ErrorState message={error} /></div>}
      {notice && (
        <p className="mt-5 rounded-2xl border border-[#DCE8F7] bg-[#EFF6FF] p-4 text-sm text-[#0A2540]" role="status">
          {notice}</p>)}

      <div className="mt-6 space-y-5 rounded-3xl border border-[#DCE8F7] bg-white p-7 shadow-sm">
        {label === "Account" && (
          accountCreated ? (
            <div>
              <h2 className="text-lg font-bold text-[#0A2540]">Account ready</h2>
              <p className="mt-1 text-sm text-[#5B7290]">
                You are signed in as {fields.full_name || user?.full_name} ({fields.email || user?.email}).
                Continue to complete your {meta.title.toLowerCase()} profile.
              </p>
            </div>
          ) : (
            <>
              <Field label="Full name">
                <Input autoComplete="name" value={fields.full_name}
                  onChange={(e) => set("full_name", e.target.value)} /></Field>
              <Field label="Email">
                <Input type="email" autoComplete="email" value={fields.email}
                  onChange={(e) => set("email", e.target.value)} /></Field>
              <Field label="Password">
                <Input type="password" autoComplete="new-password" value={password}
                  onChange={(e) => setPassword(e.target.value)} /></Field>
              <p className="-mt-3 text-xs text-[#5B7290]">At least 8 characters, with letters and numbers. Your password is never saved in the draft.</p>
              <label className="flex items-start gap-2 text-sm text-[#0F2A44]">
                <input type="checkbox" className="mt-0.5" checked={fields.consent}
                  onChange={(e) => set("consent", e.target.checked)} />
                <span>I agree to the <Link href="/terms" className="font-semibold text-[#0B5ED7] hover:underline">Terms</Link> and{" "}
                  <Link href="/privacy" className="font-semibold text-[#0B5ED7] hover:underline">Privacy Policy</Link>.</span>
              </label>
              <p className="text-sm text-[#5B7290]">
                Already have an account? <Link href="/login" className="font-semibold text-[#0B5ED7] hover:underline">Sign in</Link>
                {" · "}<Link href="/join" className="font-semibold text-[#0B5ED7] hover:underline">Choose a different role</Link>
              </p>
            </>
          )
        )}

        {role === "STUDENT" && label === "Academic Profile" && (
          <>
            <Field label="Academic level">
              <Select value={fields.academic_level} onChange={(e) => set("academic_level", e.target.value)}>
                <option value="">Select your level…</option>
                {LEVELS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
              </Select></Field>
            <Field label="Institution (school / university)">
              <Input value={fields.institution} onChange={(e) => set("institution", e.target.value)} /></Field>
            <Field label="Field of study">
              <Input value={fields.field_of_study} placeholder="e.g. Computer Science"
                onChange={(e) => set("field_of_study", e.target.value)} /></Field>
            <ChipsInput label="Subjects you are studying" values={fields.subjects}
              onChange={(v) => set("subjects", v)} placeholder="Mathematics, Physics…" />
            <Field label="Your learning goals">
              <Textarea rows={3} value={fields.goals} placeholder="What do you want to achieve?"
                onChange={(e) => set("goals", e.target.value)} /></Field>
          </>
        )}

        {role === "STUDENT" && label === "Preferences" && (
          <>
            <ChipsInput label="Interests" values={fields.interests}
              onChange={(v) => set("interests", v)} placeholder="Programming, IELTS, Biology…" />
            <ToggleChips label="Preferred learning formats"
              options={FORMATS.map((f) => ({ code: f, label: f }))}
              values={fields.formats} onChange={(v) => set("formats", v)} />
            <Field label="Preferred language">
              <Input value={fields.preferred_language}
                onChange={(e) => set("preferred_language", e.target.value)} /></Field>
            <Field label="Availability (when can you learn?)">
              <Input value={fields.availability_note} placeholder="e.g. Weekday evenings, Saturday mornings"
                onChange={(e) => set("availability_note", e.target.value)} /></Field>
            <Field label="Monthly budget up to (PKR, optional)">
              <Input type="number" min={0} value={fields.budget_max}
                onChange={(e) => set("budget_max", e.target.value)} /></Field>
          </>
        )}

        {role === "STUDENT" && label === "Readiness" && (
          <>
            <h2 className="text-lg font-bold text-[#0A2540]">Adaptive assessment readiness</h2>
            <p className="text-sm text-[#5B7290]">
              After setup you can take a short adaptive assessment. Questions adjust to your
              answers so we can spot strengths and knowledge gaps, then shape your learning
              path and teacher recommendations. It is practice, not an exam — results guide
              support, they do not block you from anything.
            </p>
            <Field label="One goal to start with (optional)">
              <Input value={fields.goal_title} placeholder="e.g. Improve Mathematics grades this term"
                onChange={(e) => set("goal_title", e.target.value)} /></Field>
            <label className="flex items-start gap-2 text-sm text-[#0F2A44]">
              <input type="checkbox" className="mt-0.5" checked={fields.readiness_consent}
                onChange={(e) => set("readiness_consent", e.target.checked)} />
              <span>I understand the adaptive assessment is for guidance and I am ready to begin when I choose.</span>
            </label>
          </>
        )}

        {role === "TEACHER" && label === "Professional Profile" && (
          <>
            <Field label="Headline">
              <Input value={fields.headline} placeholder="e.g. Mathematics teacher for Matric & Intermediate"
                onChange={(e) => set("headline", e.target.value)} /></Field>
            <Field label="Biography">
              <Textarea rows={4} value={fields.bio} placeholder="Your teaching approach and background…"
                onChange={(e) => set("bio", e.target.value)} /></Field>
            <Field label="Qualifications">
              <Textarea rows={2} value={fields.qualifications} placeholder="Degrees and certifications…"
                onChange={(e) => set("qualifications", e.target.value)} /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Experience (years)">
                <Input type="number" min={0} max={60} value={fields.experience_years}
                  onChange={(e) => set("experience_years", e.target.value)} /></Field>
              <Field label="City">
                <Input value={fields.city} onChange={(e) => set("city", e.target.value)} /></Field>
              <Field label="Languages">
                <Input value={fields.languages} placeholder="English, Urdu"
                  onChange={(e) => set("languages", e.target.value)} /></Field>
              <Field label="Teaching mode">
                <Select value={fields.teaching_mode} onChange={(e) => set("teaching_mode", e.target.value)}>
                  {MODES.map((m) => <option key={m.code} value={m.code}>{m.label}</option>)}
                </Select></Field>
            </div>
            <p className="rounded-2xl bg-[#EFF6FF] p-4 text-sm text-[#0A2540]">
              Credential documents (degree, certificates) are uploaded on the Review step —
              or later from your dashboard — and are reviewed privately by admins.
            </p>
          </>
        )}

        {role === "TEACHER" && label === "Teaching Setup" && (
          <>
            <ChipsInput label="Subjects you teach" values={fields.subjects}
              onChange={(v) => set("subjects", v)} placeholder="Mathematics, Physics…" />
            <ChipsInput label="Skills" values={fields.skills}
              onChange={(v) => set("skills", v)} placeholder="Exam preparation, IELTS…" />
            <ToggleChips label="Levels you teach" options={LEVELS}
              values={fields.levels} onChange={(v) => set("levels", v)} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Languages">
                <Input value={fields.languages} placeholder="English, Urdu"
                  onChange={(e) => set("languages", e.target.value)} /></Field>
              <Field label="Teaching mode">
                <Select value={fields.teaching_mode} onChange={(e) => set("teaching_mode", e.target.value)}>
                  {MODES.map((m) => <option key={m.code} value={m.code}>{m.label}</option>)}
                </Select></Field>
            </div>
          </>
        )}

        {role === "TEACHER" && label === "Services & Pricing" && (
          serviceSaved ? (
            <p className="text-sm text-[#5B7290]">
              Your first service “{fields.service_title}” was created and is pending review.
              You can add more from your dashboard. Weekly availability is also set from your dashboard.
            </p>
          ) : (
            <>
              <p className="text-sm text-[#5B7290]">
                Create your first service now, or skip and add listings from your dashboard.
                Weekly availability is set from your dashboard after setup.
              </p>
              <label className="flex items-center gap-2 text-sm font-medium text-[#0F2A44]">
                <input type="checkbox" checked={fields.skip_service}
                  onChange={(e) => set("skip_service", e.target.checked)} />
                Skip for now
              </label>
              {!fields.skip_service && (
                <>
                  <Field label="Service title">
                    <Input value={fields.service_title} placeholder="e.g. Matric Mathematics — complete course support"
                      onChange={(e) => set("service_title", e.target.value)} /></Field>
                  <Field label="Description">
                    <Textarea rows={3} value={fields.service_description}
                      onChange={(e) => set("service_description", e.target.value)} /></Field>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Subject">
                      <Input value={fields.service_subject} placeholder={fields.subjects[0] ?? "Subject"}
                        onChange={(e) => set("service_subject", e.target.value)} /></Field>
                    <Field label="Mode">
                      <Select value={fields.service_mode} onChange={(e) => set("service_mode", e.target.value)}>
                        {MODES.map((m) => <option key={m.code} value={m.code}>{m.label}</option>)}
                      </Select></Field>
                    <Field label="Price (PKR)">
                      <Input type="number" min={0} value={fields.service_price}
                        onChange={(e) => set("service_price", e.target.value)} /></Field>
                    <Field label="Duration (minutes)">
                      <Input type="number" min={1} max={600} value={fields.service_duration}
                        onChange={(e) => set("service_duration", e.target.value)} /></Field>
                  </div>
                </>
              )}
            </>
          )
        )}

        {role === "PSYCHOLOGIST" && label === "Credentials" && (
          <>
            <Field label="Specialization">
              <Input value={fields.specialization} placeholder="e.g. Adolescent anxiety and study stress"
                onChange={(e) => set("specialization", e.target.value)} /></Field>
            <Field label="Qualifications">
              <Textarea rows={2} value={fields.qualifications} placeholder="Degrees and professional training…"
                onChange={(e) => set("qualifications", e.target.value)} /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="License / registration number">
                <Input value={fields.license_number}
                  onChange={(e) => set("license_number", e.target.value)} /></Field>
              <Field label="Experience (years)">
                <Input type="number" min={0} max={60} value={fields.experience_years}
                  onChange={(e) => set("experience_years", e.target.value)} /></Field>
              <Field label="Languages">
                <Input value={fields.languages} placeholder="English, Urdu"
                  onChange={(e) => set("languages", e.target.value)} /></Field>
            </div>
            <Field label="Biography">
              <Textarea rows={4} value={fields.bio} placeholder="Your approach to supporting students…"
                onChange={(e) => set("bio", e.target.value)} /></Field>
            <p className="rounded-2xl bg-[#EFF6FF] p-4 text-sm text-[#0A2540]">
              Your profile is verified by an admin before it becomes publicly bookable.
            </p>
          </>
        )}

        {role === "PSYCHOLOGIST" && label === "Practice Profile" && (
          <>
            <ChipsInput label="Areas of support" values={fields.areas}
              onChange={(v) => set("areas", v)} placeholder="Anxiety, Exam stress, Sleep…" />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Session format">
                <Select value={fields.session_format} onChange={(e) => set("session_format", e.target.value)}>
                  {MODES.map((m) => <option key={m.code} value={m.code}>{m.label}</option>)}
                </Select></Field>
              <Field label="Session fee (PKR, optional)">
                <Input type="number" min={0} value={fields.session_fee}
                  onChange={(e) => set("session_fee", e.target.value)} /></Field>
            </div>
            <Field label="Availability">
              <Input value={fields.availability_note} placeholder="e.g. Mon–Thu afternoons"
                onChange={(e) => set("availability_note", e.target.value)} /></Field>
            <p className="text-sm text-[#5B7290]">
              Exact weekly availability slots can be added from your dashboard after setup.
            </p>
          </>
        )}

        {isReview && (
          <>
            <h2 className="text-lg font-bold text-[#0A2540]">Review your setup</h2>
            <dl className="divide-y divide-[#DCE8F7]">
              {summary.map(([k, v]) => (
                <div key={k} className="flex gap-4 py-2.5 text-sm">
                  <dt className="w-40 shrink-0 font-semibold text-[#0A2540]">{k}</dt>
                  <dd className="text-[#5B7290]">{v}</dd>
                </div>
              ))}
            </dl>

            {role === "STUDENT" && prediction && (
              <div className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-5">
                <h3 className="font-bold text-[#0B1F4B]">Progress prediction preview</h3>
                <p className="mt-2 text-sm text-[#475569]">
                  {prediction.predicted_score_percent != null ? (
                    <>Estimated score: <strong className="text-[#0B1F4B]">{prediction.predicted_score_percent}%</strong>
                    {prediction.risk_level ? <> (risk level: {prediction.risk_level})</> : null}. </>
                  ) : "A prediction will appear once you have assessment activity. "}
                  {prediction.summary ?? ""}
                </p>
                {prediction.status_label && <p className="mt-1 text-xs text-[#475569]">{prediction.status_label}</p>}
              </div>
            )}

            {role !== "STUDENT" && (
              <div className="rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-5">
                <h3 className="font-bold text-[#0A2540]">Verification status</h3>
                <p className="mt-2 flex items-center gap-2 text-sm text-[#5B7290]">
                  {verification ? <StatusBadge status={verification} /> : "Pending"}
                  <span>Your profile becomes publicly bookable after admin verification.</span>
                </p>
              </div>
            )}

            {role === "TEACHER" && (
              <div className="space-y-3 rounded-2xl border border-[#DCE8F7] p-5">
                <h3 className="font-bold text-[#0A2540]">Credential document</h3>
                <p className="text-sm text-[#5B7290]">
                  Upload at least one credential (degree or certificate), then submit for verification.
                </p>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input placeholder="Document title, e.g. MSc Mathematics degree" value={credTitle}
                    aria-label="Credential title" onChange={(e) => setCredTitle(e.target.value)} />
                  <Input type="file" aria-label="Credential file"
                    onChange={(e) => setCredFile(e.target.files?.[0] ?? null)} />
                  <Button type="button" variant="outline" disabled={busy} onClick={() => void uploadCredential()}>
                    <Upload className="h-4 w-4" aria-hidden /> Upload</Button>
                </div>
                <Button type="button" variant="outline" disabled={busy}
                  onClick={() => void submitVerification()}>
                  Submit for verification</Button>
              </div>
            )}

            <div className="flex flex-wrap gap-3 pt-1">
              {role === "STUDENT" && (
                <Button type="button" onClick={() => void finish("/student/assessment")}>
                  Take adaptive assessment <ArrowRight className="h-4 w-4" aria-hidden /></Button>
              )}
              <Button type="button" variant={role === "STUDENT" ? "outline" : "primary"}
                onClick={() => void finish(dashboardPath({ role } as Parameters<typeof dashboardPath>[0]))}>
                Go to dashboard <ArrowRight className="h-4 w-4" aria-hidden /></Button>
            </div>
          </>
        )}

        {/* Navigation */}
        <div className="flex items-center justify-between border-t border-[#DCE8F7] pt-5">
          <Button type="button" variant="ghost" disabled={step === 0 || busy}
            onClick={() => { setError(null); setStep((s) => Math.max(0, s - 1)); }}>
            <ArrowLeft className="h-4 w-4" aria-hidden /> Back</Button>
          {!isReview && (
            <Button type="button" disabled={busy} onClick={() => void onContinue()}>
              {busy ? "Saving…" : label === "Account" && !accountCreated ? "Create account & continue" : "Continue"}
              <ArrowRight className="h-4 w-4" aria-hidden /></Button>
          )}
        </div>
      </div>
      <p className="mt-4 text-center text-xs text-[#5B7290]">
        Draft saved on this device only. Fields without a backend home yet are stored via a
        labelled placeholder and marked as such in the app.
      </p>
    </div>
  );
}
