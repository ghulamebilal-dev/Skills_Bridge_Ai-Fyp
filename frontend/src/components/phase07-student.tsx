"use client";
/** Phase 07 student AI Teaching Assistant: image-style navy hero,
 * conversations rail (left), chat (centre), quick prompts / study tools /
 * real learning stats (right). Mobile collapses the rails behind tabs.
 * All names and numbers come from the Phase 07 API — nothing illustrative
 * from the reference image is hard-coded as data. */
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BarChart3, Bot, CalendarCheck, Check, ChevronRight, ClipboardList,
  Code2, Eraser, FileText, Layers, Lightbulb, MessageSquare, Pencil,
  Plus, RotateCcw, Search, Send, ShieldCheck, Sparkles, Target,
  ThumbsDown, ThumbsUp, Trash2, Trophy, X, Zap,
} from "lucide-react";
import { Badge, Button, EmptyState, Field, Input, Select, Spinner, Textarea } from "@/components/ui";
import { EmptyNote, ProgressBar } from "@/components/role-shell";
import { CopyButton, Markdown } from "@/components/phase07-markdown";
import {
  CitationCards, StudyToolsSection, type ToolKind,
} from "@/components/phase07-tools";
import {
  featureEnabled, feedbackState, itemsOf, modesFromContext, p7, p7del,
  p7ErrorMessage, p7patch, p7post, prettyKey, providerBadge,
  type ChatMsg, type ChatResult, type ConversationDetail,
  type ConversationSummary, type Phase07Context, type Phase07Status,
  type Quota,
} from "@/lib/phase07";

const QUICK_PROMPTS = [
  "Explain this topic in simple words",
  "Help me understand this code",
  "Give me practice questions",
  "Summarize this lesson",
  "Create a study plan",
  "Find my weak areas",
];
const SUGGESTED_PROMPTS = [
  "What should I study next based on my progress?",
  "Explain a difficult concept from my course with an example",
  "Quiz me on what I learned recently",
  "Make a revision plan for this week",
];
const CODE_LANGUAGES = [
  "python", "javascript", "typescript", "java", "c", "cpp", "csharp",
  "php", "html", "css", "sql", "other",
];

function fmtWhen(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return `Today, ${time}`;
  const yesterday = new Date(now); yesterday.setDate(now.getDate() - 1);
  if (d.toDateString() === yesterday.toDateString()) return `Yesterday, ${time}`;
  return d.toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
}

/** Original CSS/SVG robot motif (not the reference image asset). */
function RobotMotif({ className = "h-28 w-28" }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 120" className={`${className} sb-float shrink-0`}
      role="img" aria-label="SkillBridge AI robot assistant">
      <defs>
        <linearGradient id="p7-bot" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#e8f6ff" />
          <stop offset="55%" stopColor="#9fd8ff" />
          <stop offset="100%" stopColor="#2b9fff" />
        </linearGradient>
        <radialGradient id="p7-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#00c2ff" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#00c2ff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="60" cy="58" r="54" fill="url(#p7-glow)" />
      <line x1="60" y1="14" x2="60" y2="28" stroke="#00c2ff" strokeWidth="4" strokeLinecap="round" />
      <circle cx="60" cy="11" r="5" fill="#00c2ff" />
      <rect x="26" y="28" width="68" height="52" rx="24" fill="url(#p7-bot)" />
      <rect x="36" y="40" width="48" height="30" rx="15" fill="#041544" />
      <circle cx="50" cy="55" r="5" fill="#00e5ff" />
      <circle cx="70" cy="55" r="5" fill="#00e5ff" />
      <path d="M50 66 Q60 72 70 66" stroke="#00e5ff" strokeWidth="3"
        fill="none" strokeLinecap="round" />
      <rect x="18" y="46" width="8" height="18" rx="4" fill="#2b9fff" />
      <rect x="94" y="46" width="8" height="18" rx="4" fill="#2b9fff" />
      <path d="M42 84 Q60 78 78 84 L84 108 Q60 114 36 108 Z" fill="url(#p7-bot)" />
      <circle cx="60" cy="96" r="6" fill="#041544" />
      <circle cx="60" cy="96" r="3" fill="#00e5ff" />
    </svg>
  );
}

function Hero({ status }: { status?: Phase07Status | null }) {
  const chips = [
    { icon: MessageSquare, label: "Get Answers" },
    { icon: Lightbulb, label: "Learn Better" },
    { icon: Target, label: "Solve Problems" },
    { icon: Trophy, label: "Achieve More" },
  ];
  return (
    <section aria-label="AI Teaching Assistant"
      className="sb-navy-bg relative overflow-hidden rounded-3xl px-5 py-6 text-white shadow-[0_18px_44px_rgba(4,42,110,0.4)] sm:px-8">
      <div aria-hidden className="pointer-events-none absolute -right-16 -top-24 h-72 w-72 rounded-full bg-cyan-400/20 blur-3xl" />
      <div aria-hidden className="pointer-events-none absolute -bottom-28 left-1/3 h-56 w-56 rounded-full bg-blue-500/25 blur-3xl" />
      <div className="relative flex flex-wrap items-center gap-5">
        <RobotMotif className="hidden h-28 w-28 sm:block" />
        <div className="min-w-0 flex-1">
          <h2 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
            AI Teaching Assistant
          </h2>
          <p className="mt-1 text-sm text-blue-100 sm:text-base">
            Your intelligent learning companion for personalized support
          </p>
          <p className="mt-3 flex flex-wrap gap-2">
            {chips.map(({ icon: Icon, label }) => (
              <span key={label}
                className="inline-flex items-center gap-1.5 rounded-full border border-cyan-300/40 bg-white/10 px-3.5 py-1.5 text-xs font-semibold backdrop-blur">
                <Icon className="h-3.5 w-3.5 text-cyan-300" aria-hidden /> {label}
              </span>
            ))}
          </p>
          <p className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-cyan-400/15 px-3 py-1 text-xs font-semibold text-cyan-200">
            <span aria-hidden className="h-2 w-2 rounded-full bg-emerald-400" />
            {providerBadge(status)}
          </p>
        </div>
        <p aria-hidden
          className="hidden -rotate-3 text-2xl font-extrabold italic text-cyan-200 drop-shadow-[0_0_14px_rgba(0,194,255,0.8)] xl:block">
          Ask. Learn. Excel.
        </p>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------ messages */

function MessageBubble({ message, onFollowup, onRegenerated, busy }: {
  message: ChatMsg;
  onFollowup: (text: string) => void;
  onRegenerated: (m: ChatMsg) => void;
  busy: boolean;
}) {
  const [feedback, setFeedback] = useState<boolean | null>(
    feedbackState(message.feedback));
  const [note, setNote] = useState<string | null>(null);
  const isUser = message.role === "user";
  const isLocal = message.id.startsWith("local-");

  const sendFeedback = useMutation({
    mutationFn: (helpful: boolean) =>
      p7post(`/messages/${message.id}/feedback`, { helpful }),
    onSuccess: (_d, helpful) => { setFeedback(helpful); setNote(null); },
    onError: (e) => setNote(p7ErrorMessage(e)),
  });
  const regenerate = useMutation({
    mutationFn: () => p7post<ChatResult | ChatMsg>(
      `/messages/${message.id}/regenerate`),
    onSuccess: (data) => {
      const m = (data as ChatResult).message ?? (data as ChatMsg);
      if (m && typeof m === "object" && "content" in m) onRegenerated(m);
      setNote(null);
    },
    onError: (e) => setNote(p7ErrorMessage(e)),
  });

  if (isUser) {
    return (
      <li className="flex justify-end">
        <article aria-label="Your message"
          className="max-w-[92%] rounded-3xl rounded-br-lg bg-gradient-to-br from-[#0077ff] to-[#0B5ED7] px-4.5 py-3.5 text-white shadow-[0_10px_24px_rgba(0,119,255,0.35)] sm:max-w-[78%]">
          <div className="[&_a]:text-cyan-200 [&_code]:bg-white/20 [&_code]:text-white [&_h3]:text-white [&_h4]:text-white">
            <Markdown content={message.content} />
          </div>
          {message.created_at && (
            <p className="mt-1.5 flex items-center justify-end gap-1 text-[11px] text-blue-100">
              {fmtWhen(message.created_at)}
              <Check className="h-3.5 w-3.5 text-cyan-300" aria-hidden />
            </p>)}
        </article>
      </li>
    );
  }

  return (
    <li className="flex items-start gap-2.5">
      <span aria-hidden
        className="sb-navy-bg mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-cyan-300 shadow-[0_6px_16px_rgba(4,42,110,0.4)]">
        <Bot className="h-5 w-5" />
      </span>
      <article aria-label="Assistant answer"
        className="min-w-0 max-w-[92%] flex-1 rounded-3xl rounded-tl-lg border border-[#DCE8F7] bg-white px-4.5 py-3.5 text-[#0F2A44] shadow-[0_8px_22px_rgba(4,42,110,0.07)] sm:max-w-[86%]">
        <p className="mb-2 flex flex-wrap items-center gap-1.5">
          {message.agent && <Badge>{prettyKey(message.agent)}</Badge>}
          {(message.mode_label || message.provider_mode) && (
            <Badge tone="grey">
              {message.mode_label ?? prettyKey(message.provider_mode)}
            </Badge>)}
          {message.created_at && (
            <span className="text-[11px] text-[#5B7290]">
              {fmtWhen(message.created_at)}
            </span>)}
        </p>
        <Markdown content={message.content} />
        <CitationCards citations={message.citations} />
        {message.followups && message.followups.length > 0 && (
          <p className="mt-3 flex flex-wrap gap-2" aria-label="Suggested follow-ups">
            {message.followups.map((f) => (
              <button key={f} type="button" disabled={busy}
                onClick={() => onFollowup(f)}
                className="rounded-full border border-[#00c2ff]/60 bg-[#F5F9FF] px-3.5 py-1.5 text-xs font-semibold text-[#0077e6] transition hover:bg-[#EFF6FF] hover:shadow-[0_0_14px_rgba(0,194,255,0.35)] disabled:opacity-50 motion-reduce:transition-none">
                {f}
              </button>
            ))}
          </p>
        )}
        {!isLocal && (
          <p className="mt-3 flex flex-wrap items-center gap-1 border-t border-[#EFF6FF] pt-2">
            <CopyButton text={message.content} />
            <button type="button" disabled={regenerate.isPending || busy}
              onClick={() => regenerate.mutate()}
              className="inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs font-semibold text-[#5B7290] transition hover:bg-[#EFF6FF] hover:text-[#0077e6] disabled:opacity-50">
              <RotateCcw className="h-3.5 w-3.5" aria-hidden />
              {regenerate.isPending ? "Regenerating…" : "Regenerate"}
            </button>
            <span className="ml-auto flex items-center gap-1">
              <span className="text-xs text-[#5B7290]">Helpful?</span>
              <button type="button" aria-label="This answer was helpful"
                aria-pressed={feedback === true}
                disabled={sendFeedback.isPending}
                onClick={() => sendFeedback.mutate(true)}
                className={`rounded-full p-1.5 transition hover:bg-emerald-50 ${feedback === true ? "bg-emerald-100 text-emerald-700" : "text-[#5B7290]"}`}>
                <ThumbsUp className="h-4 w-4" aria-hidden />
              </button>
              <button type="button" aria-label="This answer was not helpful"
                aria-pressed={feedback === false}
                disabled={sendFeedback.isPending}
                onClick={() => sendFeedback.mutate(false)}
                className={`rounded-full p-1.5 transition hover:bg-red-50 ${feedback === false ? "bg-red-100 text-red-700" : "text-[#5B7290]"}`}>
                <ThumbsDown className="h-4 w-4" aria-hidden />
              </button>
            </span>
          </p>
        )}
        {note && <p className="mt-2 text-xs text-red-700" role="alert">{note}</p>}
      </article>
    </li>
  );
}

/* --------------------------------------------------------------- stats */

function StatsCard({ ctx, loading }: {
  ctx?: Phase07Context | null; loading: boolean;
}) {
  const stats = ctx?.stats;
  const pct = Math.max(0, Math.min(100, stats?.overall_progress_percent ?? 0));
  const r = 34;
  const circumference = 2 * Math.PI * r;
  return (
    <section aria-label="Your learning stats" className="sb-card p-5">
      <h3 className="flex items-center gap-2 font-bold text-[#0F2A44]">
        <BarChart3 className="h-5 w-5 text-[#0077e6]" aria-hidden />
        Your Learning Stats
      </h3>
      {loading && <Spinner label="Loading your stats…" />}
      {!loading && !stats && (
        <p className="mt-3"><EmptyNote>
          Your learning stats will appear here once your course activity loads.
        </EmptyNote></p>)}
      {stats && (
        <>
          <div className="mt-4 flex items-center gap-4">
            <div className="relative h-24 w-24 shrink-0" role="img"
              aria-label={`Overall course progress ${Math.round(pct)} percent`}>
              <svg viewBox="0 0 84 84" className="h-24 w-24 -rotate-90">
                <circle cx="42" cy="42" r={r} fill="none" stroke="#EFF6FF" strokeWidth="9" />
                <circle cx="42" cy="42" r={r} fill="none" stroke="#0090ff"
                  strokeWidth="9" strokeLinecap="round"
                  strokeDasharray={circumference}
                  strokeDashoffset={circumference * (1 - pct / 100)} />
              </svg>
              <span className="absolute inset-0 flex items-center justify-center text-lg font-extrabold text-[#0F2A44]">
                {Math.round(pct)}%
              </span>
            </div>
            <div className="min-w-0 text-sm">
              <p className="font-bold text-[#0F2A44]">Course Progress</p>
              {stats.lessons_total != null && (
                <p className="mt-1 inline-block rounded-full bg-[#EFF6FF] px-2.5 py-0.5 text-xs font-semibold text-[#0077e6]">
                  {stats.lessons_done ?? 0} / {stats.lessons_total} Lessons
                </p>)}
              <ul className="mt-2 space-y-0.5 text-[#47617f]">
                {stats.enrolled != null && (
                  <li><strong className="text-[#0F2A44]">{stats.enrolled}</strong> enrolled courses</li>)}
                {stats.completed != null && (
                  <li><strong className="text-[#0F2A44]">{stats.completed}</strong> completed</li>)}
                {stats.total_xp != null && (
                  <li className="flex items-center gap-1">
                    <Trophy className="h-3.5 w-3.5 text-amber-500" aria-hidden />
                    <strong className="text-[#0F2A44]">{stats.total_xp}</strong> total XP
                  </li>)}
              </ul>
            </div>
          </div>
          {ctx?.academic_level && (
            <p className="mt-3 text-xs text-[#5B7290]">
              Academic level: <strong className="text-[#0F2A44]">
                {prettyKey(ctx.academic_level)}</strong>
            </p>)}
          {ctx?.weak_areas && ctx.weak_areas.length > 0 && (
            <p className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
              <strong className="text-[#0F2A44]">Focus areas:</strong>
              {ctx.weak_areas.slice(0, 5).map((w) => (
                <Badge key={w} tone="amber">{w}</Badge>))}
            </p>)}
          {ctx?.strengths && ctx.strengths.length > 0 && (
            <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
              <strong className="text-[#0F2A44]">Strengths:</strong>
              {ctx.strengths.slice(0, 5).map((s) => (
                <Badge key={s} tone="mint">{s}</Badge>))}
            </p>)}
        </>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- page */

export function StudentAssistant() {
  const params = useSearchParams();
  const assignmentId = params.get("assignment_id") ?? "";
  const paramCourseId = params.get("course_id") ?? "";
  const qc = useQueryClient();

  const [mobileTab, setMobileTab] = useState<"chat" | "conversations" | "tools">("chat");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState("simple");
  const [courseId, setCourseId] = useState(paramCourseId);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [quotaOverride, setQuotaOverride] = useState<Quota | null>(null);
  const [codeOpen, setCodeOpen] = useState(false);
  const [code, setCode] = useState("");
  const [codeLanguage, setCodeLanguage] = useState("python");
  const [tool, setTool] = useState<ToolKind>("study");
  const [presetStudyType, setPresetStudyType] = useState<string | undefined>(undefined);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [toolsScrollNonce, setToolsScrollNonce] = useState(0);
  const bottomRef = useRef<HTMLDivElement>(null);
  const toolsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(t);
  }, [search]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length]);
  useEffect(() => {
    if (toolsScrollNonce > 0)
      toolsRef.current?.scrollIntoView({ block: "start" });
  }, [toolsScrollNonce]);

  const status = useQuery({
    queryKey: ["phase07-status"],
    queryFn: () => p7<Phase07Status>("/status"), retry: 1,
  });
  const context = useQuery({
    queryKey: ["phase07-context"],
    queryFn: () => p7<Phase07Context>("/context"), retry: 1,
  });
  const conversations = useQuery({
    queryKey: ["phase07-conversations", debouncedSearch],
    queryFn: () => p7<{ items?: ConversationSummary[] } | ConversationSummary[]>(
      `/conversations${debouncedSearch ? `?q=${encodeURIComponent(debouncedSearch)}` : ""}`),
    retry: 1,
  });
  const conversationItems = itemsOf(conversations.data);
  const courses = context.data?.enrolled_courses ?? [];
  const modes = modesFromContext(context.data);
  const quota = quotaOverride ?? status.data?.quota;
  const chatEnabled = featureEnabled(status.data, "chat");

  const invalidateConversations = () =>
    void qc.invalidateQueries({ queryKey: ["phase07-conversations"] });

  const openConversation = useMutation({
    mutationFn: (id: string) =>
      p7<ConversationDetail>(`/conversations/${id}`),
    onSuccess: (data) => {
      setConversationId(data.id);
      setMessages(data.messages ?? []);
      if (data.course_id) setCourseId(data.course_id);
      setError(null);
      setMobileTab("chat");
    },
    onError: (e) => setError(p7ErrorMessage(e)),
  });

  const newChat = useMutation({
    mutationFn: () => p7post<ConversationDetail>("/conversations", {
      ...(courseId ? { course_id: courseId } : {}),
    }),
    onSuccess: (data) => {
      setConversationId(data.id ?? null);
      setMessages(data.messages ?? []);
      setError(null);
      setMobileTab("chat");
      invalidateConversations();
    },
    onError: () => {
      // Still give the student a fresh local chat; the first message will
      // create the conversation server-side via POST /chat.
      setConversationId(null);
      setMessages([]);
      setMobileTab("chat");
    },
  });

  const rename = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      p7patch(`/conversations/${id}`, { title }),
    onSuccess: () => { setRenamingId(null); invalidateConversations(); },
    onError: (e) => setError(p7ErrorMessage(e)),
  });
  const removeConversation = useMutation({
    mutationFn: (id: string) => p7del(`/conversations/${id}`),
    onSuccess: (_d, id) => {
      setConfirmDeleteId(null);
      if (conversationId === id) { setConversationId(null); setMessages([]); }
      invalidateConversations();
    },
    onError: (e) => setError(p7ErrorMessage(e)),
  });
  const clearConversation = useMutation({
    mutationFn: (id: string) => p7post(`/conversations/${id}/clear`),
    onSuccess: () => { setMessages([]); invalidateConversations(); },
    onError: (e) => setError(p7ErrorMessage(e)),
  });

  const chat = useMutation({
    mutationFn: (payload: {
      message: string; code?: string; language?: string;
    }) => p7post<ChatResult>("/chat", {
      ...(conversationId ? { conversation_id: conversationId } : {}),
      message: payload.message,
      mode,
      ...(courseId ? { course_id: courseId } : {}),
      ...(assignmentId ? { assignment_id: assignmentId } : {}),
      ...(payload.code ? { code: payload.code } : {}),
      ...(payload.language ? { language: payload.language } : {}),
    }),
    onSuccess: (data) => {
      if (data.conversation_id) setConversationId(data.conversation_id);
      if (data.quota) setQuotaOverride(data.quota);
      if (data.message) {
        setMessages((prev) => [...prev, data.message as ChatMsg]);
      } else {
        setMessages((prev) => [...prev, {
          id: `local-answer-${Date.now()}`, role: "assistant",
          content: "The assistant returned no answer. Please try again.",
        }]);
      }
      invalidateConversations();
      void qc.invalidateQueries({ queryKey: ["phase07-status"] });
    },
    onError: (e) => setError(p7ErrorMessage(e)),
  });

  const send = (text: string, withCode = false) => {
    const message = text.trim()
      || (withCode && code.trim() ? "Please help me understand this code." : "");
    if (!message || chat.isPending || !chatEnabled) return;
    setError(null);
    setInput("");
    const attached = withCode && code.trim() ? code : undefined;
    setMessages((prev) => [...prev, {
      id: `local-${Date.now()}`, role: "user",
      content: attached
        ? `${message}\n\n\`\`\`${codeLanguage}\n${attached}\n\`\`\``
        : message,
      created_at: new Date().toISOString(),
    }]);
    chat.mutate({
      message,
      ...(attached ? { code: attached, language: codeLanguage } : {}),
    });
    if (attached) { setCode(""); setCodeOpen(false); }
  };

  const openTool = (kind: ToolKind, studyType?: string) => {
    setTool(kind);
    setPresetStudyType(studyType);
    setMobileTab("tools");
    setToolsScrollNonce((n) => n + 1);
  };

  const studyTools: {
    label: string; icon: typeof FileText; action: () => void;
  }[] = [
    { label: "Generate Study Notes", icon: FileText,
      action: () => openTool("study", "notes") },
    { label: "Create Flashcards", icon: Layers,
      action: () => openTool("study", "flashcards") },
    { label: "Practice Quiz", icon: ClipboardList,
      action: () => openTool("practice") },
    { label: "Get Learning Insights", icon: Sparkles,
      action: () => openTool("insights") },
    { label: "Plan My Revision", icon: CalendarCheck,
      action: () => openTool("study", "revision_plan") },
  ];

  const railVisibility = (tab: typeof mobileTab) =>
    mobileTab === tab ? "block" : "hidden lg:block";

  return (
    <div className="min-w-0 space-y-5">
      <Hero status={status.data} />

      {assignmentId && (
        <div className="rounded-2xl border border-cyan-200 bg-[#EFF6FF] px-5 py-4 text-sm text-[#0F2A44]"
          role="note">
          <p className="flex items-start gap-2.5">
            <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#0077e6]" aria-hidden />
            <span>
              <strong>Assignment guidance mode.</strong> You opened the assistant
              from an assignment, so answers will guide you with hints,
              explanations and examples for that assignment.
              <span className="mt-1 block text-[#47617f]">
                Academic integrity: use this to understand the work, then write
                your submission in your own words. If your teacher has set an
                AI policy for this assignment, the assistant follows it and
                will tell you when something is not allowed.
              </span>
            </span>
          </p>
        </div>
      )}

      {(status.isError || context.isError) && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          role="alert">
          Some AI assistant information could not be loaded
          {status.isError ? `: ${p7ErrorMessage(status.error)}` : ""}
          {context.isError ? ` ${p7ErrorMessage(context.error)}` : ""}
          {" "}You can still try chatting below.
        </p>
      )}

      {/* Mobile rail tabs */}
      <div role="tablist" aria-label="Assistant sections"
        className="flex gap-1 rounded-full border border-[#DCE8F7] bg-white p-1 lg:hidden">
        {([["conversations", "Conversations"], ["chat", "Chat"],
          ["tools", "Tools & Stats"]] as const).map(([key, label]) => (
          <button key={key} type="button" role="tab"
            aria-selected={mobileTab === key}
            onClick={() => setMobileTab(key)}
            className={`flex-1 rounded-full px-3 py-2 text-sm font-semibold transition motion-reduce:transition-none ${
              mobileTab === key
                ? "bg-gradient-to-r from-[#00b4ff] to-[#0077ff] text-white"
                : "text-[#47617f]"}`}>
            {label}
          </button>
        ))}
      </div>

      <div className="grid min-w-0 items-start gap-5 lg:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[280px_minmax(0,1fr)_300px]">
        {/* ------------------------------------------ conversations rail */}
        <aside aria-label="Conversations"
          className={`${railVisibility("conversations")} sb-card min-w-0 p-4`}>
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-bold text-[#0F2A44]">Conversations</h3>
            <Button className="px-3.5 py-1.5" disabled={newChat.isPending}
              onClick={() => newChat.mutate()}>
              <Plus className="h-4 w-4" aria-hidden />
              {newChat.isPending ? "Starting…" : "New Chat"}
            </Button>
          </div>
          <div className="relative mt-3">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5B7290]" aria-hidden />
            <Input value={search} onChange={(e) => setSearch(e.target.value)}
              placeholder="Search conversations…" aria-label="Search conversations"
              className="pl-9" />
          </div>
          {conversations.isLoading && <Spinner label="Loading conversations…" />}
          {conversations.isError && (
            <p className="mt-3 text-sm text-red-700" role="alert">
              {p7ErrorMessage(conversations.error)}
            </p>)}
          {conversations.data && conversationItems.length === 0 && (
            <p className="mt-3"><EmptyNote>
              {debouncedSearch
                ? `No conversations match “${debouncedSearch}”.`
                : "No conversations yet. Ask your first question in the chat."}
            </EmptyNote></p>)}
          <ul className="mt-3 space-y-1.5">
            {conversationItems.map((c) => {
              const active = conversationId === c.id;
              return (
                <li key={c.id}
                  className={`rounded-xl border-l-4 px-3 py-2.5 transition motion-reduce:transition-none ${
                    active
                      ? "border-l-[#0090ff] bg-[#EFF6FF]"
                      : "border-l-transparent hover:bg-[#F5F9FF]"}`}>
                  {renamingId === c.id ? (
                    <form className="flex items-center gap-1.5"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (renameText.trim())
                          rename.mutate({ id: c.id, title: renameText.trim() });
                      }}>
                      <Input value={renameText} autoFocus
                        aria-label="Conversation title"
                        onChange={(e) => setRenameText(e.target.value)} />
                      <button type="submit" aria-label="Save title"
                        disabled={rename.isPending}
                        className="rounded-full p-1.5 text-emerald-700 hover:bg-emerald-50">
                        <Check className="h-4 w-4" aria-hidden />
                      </button>
                      <button type="button" aria-label="Cancel rename"
                        onClick={() => setRenamingId(null)}
                        className="rounded-full p-1.5 text-[#5B7290] hover:bg-[#EFF6FF]">
                        <X className="h-4 w-4" aria-hidden />
                      </button>
                    </form>
                  ) : (
                    <>
                      <button type="button"
                        onClick={() => openConversation.mutate(c.id)}
                        aria-current={active ? "true" : undefined}
                        className="block w-full text-left">
                        <span className="flex items-start gap-2">
                          <MessageSquare className="mt-0.5 h-4 w-4 shrink-0 text-[#0077e6]" aria-hidden />
                          <span className="min-w-0">
                            <span className={`block truncate text-sm ${active ? "font-bold text-[#0B5ED7]" : "font-semibold text-[#0F2A44]"}`} dir="auto">
                              {c.title ?? "Untitled conversation"}
                            </span>
                            <span className="block text-xs text-[#5B7290]">
                              {fmtWhen(c.updated_at)}
                              {c.message_count != null
                                ? ` · ${c.message_count} messages` : ""}
                            </span>
                          </span>
                        </span>
                      </button>
                      {confirmDeleteId === c.id ? (
                        <p className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-semibold text-red-700">
                            Delete this conversation?
                          </span>
                          <button type="button" disabled={removeConversation.isPending}
                            onClick={() => removeConversation.mutate(c.id)}
                            className="rounded-full bg-red-700 px-2.5 py-1 font-semibold text-white">
                            Yes, delete
                          </button>
                          <button type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded-full border border-[#DCE8F7] px-2.5 py-1 font-semibold text-[#47617f]">
                            Keep
                          </button>
                        </p>
                      ) : (
                        <p className="mt-1 flex gap-0.5 pl-6">
                          <button type="button"
                            aria-label={`Rename ${c.title ?? "conversation"}`}
                            onClick={() => {
                              setRenamingId(c.id);
                              setRenameText(c.title ?? "");
                            }}
                            className="rounded-full p-1.5 text-[#5B7290] transition hover:bg-[#EFF6FF] hover:text-[#0077e6]">
                            <Pencil className="h-3.5 w-3.5" aria-hidden />
                          </button>
                          <button type="button"
                            aria-label={`Delete ${c.title ?? "conversation"}`}
                            onClick={() => setConfirmDeleteId(c.id)}
                            className="rounded-full p-1.5 text-[#5B7290] transition hover:bg-red-50 hover:text-red-700">
                            <Trash2 className="h-3.5 w-3.5" aria-hidden />
                          </button>
                        </p>
                      )}
                    </>
                  )}
                </li>
              );
            })}
          </ul>
          {conversationId && (
            <Button variant="outline" className="mt-3 w-full"
              disabled={clearConversation.isPending}
              onClick={() => clearConversation.mutate(conversationId)}>
              <Eraser className="h-4 w-4" aria-hidden />
              {clearConversation.isPending ? "Clearing…" : "Clear this conversation"}
            </Button>
          )}
        </aside>

        {/* ------------------------------------------------------- chat */}
        <section aria-label="Chat with the AI Teaching Assistant"
          className={`${mobileTab === "chat" ? "block" : "hidden lg:block"} sb-card min-w-0 overflow-hidden`}>
          <div className="flex flex-wrap items-center gap-3 border-b border-[#EFF6FF] px-5 py-4">
            <span aria-hidden
              className="sb-navy-bg flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-cyan-300 shadow-[0_8px_20px_rgba(4,42,110,0.4)]">
              <Bot className="h-6 w-6" />
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="truncate font-bold text-[#0F2A44]">
                SkillBridge AI Assistant
              </h3>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-[#5B7290]">
                <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                  <span aria-hidden className="h-2 w-2 rounded-full bg-emerald-500" />
                  Online
                </span>
                <span>{providerBadge(status.data)}</span>
                {quota && quota.remaining != null && (
                  <span>
                    · {quota.remaining} of {quota.daily_limit ?? "—"} AI
                    messages left today
                  </span>)}
              </p>
            </div>
          </div>

          <div className="grid gap-3 border-b border-[#EFF6FF] bg-[#F5F9FF] px-5 py-3 sm:grid-cols-2">
            <Field label="Explanation style">
              <Select value={mode} onChange={(e) => setMode(e.target.value)}
                aria-label="Explanation style">
                {modes.map((m) => (
                  <option key={m.value} value={m.value}>{m.label}</option>))}
              </Select>
            </Field>
            <Field label="Course context">
              <Select value={courseId}
                onChange={(e) => setCourseId(e.target.value)}
                aria-label="Course context">
                <option value="">General (all my learning)</option>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title}
                    {c.progress_percent != null
                      ? ` · ${Math.round(c.progress_percent)}%` : ""}
                  </option>))}
              </Select>
            </Field>
          </div>
          {context.data && courses.length === 0 && (
            <p className="border-b border-[#EFF6FF] px-5 py-2.5 text-xs text-[#5B7290]">
              You are not enrolled in a course yet, so answers use general
              learning support. Enrol in a course for course-grounded answers
              with citations.
            </p>)}

          <div className="max-h-[620px] min-h-[320px] overflow-y-auto px-4 py-5 sm:px-5">
            {openConversation.isPending && (
              <Spinner label="Loading conversation…" />)}
            {messages.length === 0 && !chat.isPending
              && !openConversation.isPending && (
              <div>
                <EmptyState title="How can I help you learn today?"
                  body="Ask about your course, paste code you are stuck on, or pick a suggested prompt." />
                <div className="mt-4 flex flex-wrap gap-2">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <button key={prompt} type="button"
                      disabled={!chatEnabled}
                      onClick={() => send(prompt)}
                      className="rounded-full border border-[#00c2ff]/60 bg-white px-3.5 py-1.5 text-sm font-medium text-[#0077e6] transition hover:bg-[#EFF6FF] hover:shadow-[0_0_14px_rgba(0,194,255,0.35)] disabled:opacity-50 motion-reduce:transition-none">
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.length > 0 && (
              <ul className="space-y-4" aria-live="polite">
                {messages.map((m) => (
                  <MessageBubble key={m.id} message={m} busy={chat.isPending}
                    onFollowup={(t) => send(t)}
                    onRegenerated={(updated) => setMessages((prev) =>
                      prev.map((x) => (x.id === m.id
                        ? { ...updated, id: updated.id ?? m.id } : x)))} />
                ))}
              </ul>
            )}
            {chat.isPending && (
              <p className="mt-4 flex items-center gap-2.5 text-sm text-[#5B7290]"
                role="status">
                <span aria-hidden
                  className="sb-navy-bg flex h-8 w-8 items-center justify-center rounded-full text-cyan-300">
                  <Bot className="h-4.5 w-4.5" />
                </span>
                <span className="inline-flex items-center gap-1 rounded-2xl border border-[#DCE8F7] bg-white px-4 py-2.5">
                  Assistant is thinking
                  <span aria-hidden className="flex gap-1">
                    {[0, 1, 2].map((d) => (
                      <span key={d}
                        className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#0090ff] motion-reduce:animate-none"
                        style={{ animationDelay: `${d * 0.15}s` }} />
                    ))}
                  </span>
                </span>
              </p>
            )}
            <div ref={bottomRef} />
          </div>

          {error && (
            <p className="mx-5 mb-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
              role="alert">{error}</p>)}
          {!chatEnabled && (
            <p className="mx-5 mb-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
              role="note">
              AI chat is currently switched off by your administrator. Your
              conversations and saved study material are still available.
            </p>)}

          <form className="border-t border-[#EFF6FF] px-4 py-4 sm:px-5"
            onSubmit={(e) => { e.preventDefault(); send(input, codeOpen); }}>
            {codeOpen && (
              <div className="mb-3 grid gap-3 rounded-2xl border border-[#DCE8F7] bg-[#F5F9FF] p-3.5 sm:grid-cols-[160px_minmax(0,1fr)]">
                <Field label="Code language">
                  <Select value={codeLanguage}
                    onChange={(e) => setCodeLanguage(e.target.value)}
                    aria-label="Code language">
                    {CODE_LANGUAGES.map((l) => (
                      <option key={l} value={l}>{prettyKey(l)}</option>))}
                  </Select>
                </Field>
                <Field label="Paste your code">
                  <Textarea rows={5} value={code} dir="ltr" spellCheck={false}
                    onChange={(e) => setCode(e.target.value)}
                    placeholder="Paste the code you want explained or debugged…"
                    className="font-mono text-[13px]" />
                </Field>
              </div>
            )}
            <div className="flex items-end gap-2">
              <button type="button" aria-pressed={codeOpen}
                aria-label={codeOpen ? "Remove attached code" : "Attach code to your question"}
                onClick={() => setCodeOpen((v) => !v)}
                className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full border transition motion-reduce:transition-none ${
                  codeOpen
                    ? "border-[#0090ff] bg-[#EFF6FF] text-[#0077e6]"
                    : "border-[#DCE8F7] bg-white text-[#5B7290] hover:border-[#00c2ff] hover:text-[#0077e6]"}`}>
                <Code2 className="h-5 w-5" aria-hidden />
              </button>
              <div className="min-w-0 flex-1">
                <label htmlFor="p7-chat-input" className="sr-only">
                  Type your question
                </label>
                <Textarea id="p7-chat-input" rows={2} value={input} dir="auto"
                  maxLength={6000}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Type your question here…"
                  className="rounded-3xl"
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      send(input, codeOpen);
                    }
                  }} />
              </div>
              <Button type="submit" className="shrink-0 px-5 py-3"
                disabled={chat.isPending || !chatEnabled
                  || (!input.trim() && !(codeOpen && code.trim()))}>
                <Send className="h-4 w-4" aria-hidden />
                {chat.isPending ? "Sending…" : "Send"}
              </Button>
            </div>
            <p className="mt-2 text-xs text-[#5B7290]">
              Press Enter to send, Shift+Enter for a new line. Answers cite
              your course material when it is used — always check important
              details with your teacher.
            </p>
          </form>
        </section>

        {/* -------------------------------------------- right rail */}
        <div className={`${railVisibility("tools")} min-w-0 space-y-5 lg:col-span-2 xl:col-span-1`}>
          <div className="grid items-start gap-5 md:grid-cols-2 xl:grid-cols-1">
            <section aria-label="Quick prompts" className="sb-card p-5">
              <h3 className="flex items-center gap-2 font-bold text-[#0F2A44]">
                <Zap className="h-5 w-5 text-[#0077e6]" aria-hidden />
                Quick Prompts
              </h3>
              <ul className="mt-3 space-y-2">
                {QUICK_PROMPTS.map((prompt) => (
                  <li key={prompt}>
                    <button type="button" disabled={chat.isPending || !chatEnabled}
                      onClick={() => { setMobileTab("chat"); send(prompt); }}
                      className="w-full rounded-full border border-[#DCE8F7] bg-[#F5F9FF] px-4 py-2.5 text-left text-sm font-medium text-[#0F2A44] transition hover:border-[#00c2ff] hover:bg-[#EFF6FF] hover:shadow-[0_0_14px_rgba(0,194,255,0.3)] disabled:opacity-50 motion-reduce:transition-none">
                      {prompt}
                    </button>
                  </li>
                ))}
              </ul>
            </section>

            <section aria-label="AI study tools" className="sb-card p-5">
              <h3 className="flex items-center gap-2 font-bold text-[#0F2A44]">
                <Sparkles className="h-5 w-5 text-[#0077e6]" aria-hidden />
                AI Study Tools
              </h3>
              <ul className="mt-2 divide-y divide-[#EFF6FF]">
                {studyTools.map(({ label, icon: Icon, action }) => (
                  <li key={label}>
                    <button type="button" onClick={action}
                      className="flex w-full items-center gap-3 py-3 text-left text-sm font-semibold text-[#0F2A44] transition hover:text-[#0077e6] motion-reduce:transition-none">
                      <span aria-hidden
                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-[#e3f2ff] to-[#cfe9ff] text-[#0077e6]">
                        <Icon className="h-4 w-4" />
                      </span>
                      <span className="min-w-0 flex-1">{label}</span>
                      <ChevronRight className="h-4 w-4 shrink-0 text-[#5B7290]" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          <StatsCard ctx={context.data} loading={context.isLoading} />

          {courses.length > 0 && (
            <section aria-label="My courses progress" className="sb-card p-5">
              <h3 className="font-bold text-[#0F2A44]">My Courses</h3>
              <ul className="mt-3 space-y-3">
                {courses.slice(0, 5).map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => {
                      setCourseId(c.id); setMobileTab("chat");
                    }}
                      className="block w-full text-left"
                      aria-label={`Use ${c.title} as chat course context`}>
                      <span className="mb-1 block truncate text-sm font-semibold text-[#0F2A44]">
                        {c.title}
                      </span>
                      <ProgressBar percent={c.progress_percent ?? 0}
                        label="Progress" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>

      <div ref={toolsRef} className="scroll-mt-24">
        <StudyToolsSection tool={tool} onToolChange={setTool}
          courses={courses} defaultCourseId={courseId}
          presetStudyType={presetStudyType} status={status.data} />
      </div>
    </div>
  );
}
