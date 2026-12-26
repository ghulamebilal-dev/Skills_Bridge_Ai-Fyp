/** Phase 07 AI Teaching Assistant smoke + screenshots.
 * Real UI workflow, provider NOT configured (honest course-grounded
 * fallback): student chats about the seeded demo Python course with
 * citations, switches explanation mode, quick prompt, conversation
 * new/rename/search/delete, code explanation, study notes + flashcards
 * flip, practice generate/attempt/submit (score + XP), insights,
 * assignment guidance allowed then policy-blocked (teacher sets
 * not_allowed -> 403 UI message); teacher uploads/toggles/reindexes
 * knowledge, FAQ aggregate + usage; admin /admin/ai status/usage/index
 * health with no key shown; mobile 390px overflow; Phase 1-6 spots.
 * Backend :8000 seeded (EXPOSE_DEV_TOKENS=true, admin
 * admin@skillbridge.example / AdminPass123, demo teacher4/student
 * DemoPass123), frontend production build :3000.
 * Usage: node frontend/scripts/phase07-smoke.mjs */
import { firefox, chromium } from "playwright-core";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://127.0.0.1:3000";
const API = process.env.SB_API_URL ?? "http://127.0.0.1:8000/api/v1";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..",
                      "docs", "screenshots", "phase07");
await mkdir(OUT, { recursive: true });
let browser;
try { browser = await firefox.launch(); } catch { browser = await chromium.launch(); }
const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
  if (!ok) process.exitCode = 1;
};
const shot = async (page, name, full = false) => {
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(OUT, name), fullPage: full });
  console.log(`shot  ${name}`);
};
const api = async (method, url, token, body) => {
  const res = await fetch(`${API}${url}`, { method,
    headers: { "Content-Type": "application/json",
               ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined });
  const text = await res.text();
  let json = null; try { json = JSON.parse(text); } catch { /* text */ }
  return { status: res.status, ok: res.ok, json, text };
};
async function apiLogin(email, password) {
  let r = await api("POST", "/auth/login", null, { email, password });
  if (r.json?.requires_2fa) {
    r = await api("POST", "/auth/2fa/verify", null,
      { code: r.json.dev_2fa_code, challenge_token: r.json.challenge_token });
  }
  return r.json.access_token;
}
const login = async (p, email, password) => {
  await p.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  await p.fill("#email", email);
  await p.fill("#password", password);
  await p.click('button[type="submit"]');
  await p.waitForTimeout(1500);
  if (await p.locator("#code").count()) {
    await p.click('button[type="submit"]');
    await p.waitForTimeout(1500);
  }
  await p.waitForTimeout(800);
};
const bodyText = async (p) => p.locator("body").innerText();
const waitText = async (p, needle, timeout = 20000) => {
  try {
    await p.waitForFunction(
      (n) => document.body.innerText.toLowerCase().includes(n.toLowerCase()),
      needle, { timeout });
    return true;
  } catch { return false; }
};
const sendChat = async (p, message) => {
  await p.getByLabel("Type your question").fill(message);
  await p.getByRole("button", { name: /^Send$/ }).click();
};

/* ------------------------------------------------------------- API setup */
const stamp = Date.now();
const teacherToken = await apiLogin("demo.teacher4@skillbridge.example", "DemoPass123");
const studentToken = await apiLogin("demo.student@skillbridge.example", "DemoPass123");
const adminToken = await apiLogin("admin@skillbridge.example", "AdminPass123");
const mine = await api("GET", "/lms/courses/mine", teacherToken);
const course = (mine.json?.items ?? []).find(
  (c) => c.title.includes("Python Basics for Beginners"));
const enroll = course
  ? await api("POST", `/lms/courses/${course.id}/enroll`, studentToken) : null;
const assignments = course
  ? await api("GET", `/lms/courses/${course.id}/assignments`, teacherToken) : null;
const assignment = assignments?.json?.items?.[0];
const status = await api("GET", "/phase07/status", studentToken);
check("API setup: logins + seeded demo course + enrolment + assignment",
  !!(teacherToken && studentToken && adminToken && course && assignment
     && (enroll.ok || enroll.status === 409)),
  course?.title ?? "course missing");
check("provider honestly not configured (API status)",
  status.json?.llm?.configured === false
  && /not configured/i.test(status.json?.llm?.label ?? ""),
  status.json?.llm?.label ?? "");
/* Deterministic starting state + headroom for repeat runs same day. */
const cfgBefore = (await api("GET", "/phase07/admin/ai-config", adminToken)).json;
const quotaNow = status.json?.quota ?? {};
await api("PUT", "/phase07/admin/ai-config", adminToken,
  { ...(quotaNow.remaining < 30
       ? { daily_quota: (quotaNow.used_today ?? 0) + 60 } : {}),
    features: { chat: true, study: true, practice: true,
    insights: true, programming: true, assignment_guidance: true } });
if (assignment) await api("PUT",
  `/phase07/teacher/assignments/${assignment.id}/ai-policy`, teacherToken,
  { policy: "concepts_only" });
const xpBefore = (await api("GET", "/phase07/context", studentToken))
  .json?.stats?.total_xp ?? 0;

/* ------------------------------------------------------------- student */
const sctx = await browser.newContext({ viewport: { width: 1600, height: 1150 } });
const sp = await sctx.newPage();
sp.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 200)));
await login(sp, "demo.student@skillbridge.example", "DemoPass123");
await sp.goto(`${BASE}/student/assistant`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1500);
let text = await bodyText(sp);
check("student assistant hero + honest not-configured badge",
  text.includes("AI Teaching Assistant")
  && /course-grounded/i.test(text) && /not configured/i.test(text)
  && text.includes("Quick Prompts") && text.includes("Your Learning Stats"));
await sp.getByLabel("Course context").first().selectOption(course.id);
await sendChat(sp, "What is a variable in Python?");
check("grounded answer about seeded course content",
  await waitText(sp, "name bound to a value"));
text = await bodyText(sp);
check("citation card (Sources + lesson title)",
  text.includes("SOURCES") && text.includes("Variables and types"));
await sp.evaluate(() => window.scrollTo(0, 0));
await shot(sp, "assistant-chat.png");
await sp.getByText("SOURCES").first().scrollIntoViewIfNeeded();
await sp.evaluate(() => window.scrollBy(0, -140));
await shot(sp, "citations.png");
await sp.evaluate(() => window.scrollTo(0, 0));

await sp.getByLabel("Explanation style").selectOption("step_by_step");
await sendChat(sp, "How do for loops work in Python?");
check("explanation mode switch (step-by-step answer)",
  await waitText(sp, "step by step"));
await sp.getByRole("button", { name: "Find my weak areas" }).first().click();
check("quick prompt answered from real activity",
  await waitText(sp, "Based on your real activity"));

/* conversation lifecycle on a fresh chat */
await sp.getByRole("button", { name: /New Chat/ }).click();
await sp.waitForTimeout(1000);
await sendChat(sp, "What is a function in Python?");
await waitText(sp, "groups reusable code");
await sp.waitForTimeout(1200);
const renamed = `Smoke Renamed Chat ${stamp}`;
await sp.getByRole("button", { name: /^Rename / }).first().click();
await sp.getByLabel("Conversation title").fill(renamed);
await sp.getByRole("button", { name: "Save title" }).click();
check("conversation renamed", await waitText(sp, renamed));
await sp.getByLabel("Search conversations").fill(renamed);
await sp.waitForTimeout(1200);
text = await bodyText(sp);
check("conversation search filters list", text.includes(renamed));
await sp.getByLabel("Search conversations").fill("");
await sp.waitForTimeout(1200);
await sp.getByRole("button", { name: `Delete ${renamed}` }).click();
await sp.getByRole("button", { name: "Yes, delete" }).click();
await sp.waitForTimeout(1500);
text = await bodyText(sp);
check("conversation deleted", !text.includes(renamed));

/* code explanation (attach, never executed) */
await sp.getByRole("button", { name: "Attach code to your question" }).click();
await sp.getByLabel("Paste your code").fill(
  "def greet(name):\n    return 'Hello ' + name\n\nprint(greet('Ameer'))");
await sendChat(sp, "Explain this code");
check("code explanation attached + static (no execution)",
  await waitText(sp, "never execute"));

/* study notes + flashcards */
await sp.getByRole("button", { name: /Generate Study Notes/ }).click();
await sp.waitForTimeout(1000);
await sp.getByLabel("Topic (optional)").first()
  .fill("Python variables and loops");
await sp.getByRole("button", { name: /^Generate$/ }).click();
check("study notes generated with sources",
  await waitText(sp, "Generated from your course material"));
await sp.getByLabel("Study material type").selectOption("flashcards");
await sp.getByRole("button", { name: /^Generate$/ }).click();
await waitText(sp, "Flashcards ·");
await sp.getByRole("button", { name: /Flip flashcard/ }).click();
await sp.waitForTimeout(600);
text = await bodyText(sp);
check("flashcards generated + flip shows answer",
  /Flashcards · 1 of \d+/.test(text) && text.includes("ANSWER"));
await sp.getByText(/Flashcards ·/).first().scrollIntoViewIfNeeded();
await shot(sp, "study-flashcards.png");

/* practice */
await sp.getByRole("tab", { name: /Practice Quiz/ }).click();
await sp.waitForTimeout(600);
await sp.getByLabel("Topic (optional)").first().fill("Python variables");
await sp.getByLabel("Practice difficulty").selectOption("intermediate");
await sp.getByRole("button", { name: /Generate practice quiz/ }).click();
await waitText(sp, "Practice — not graded");
await sp.waitForTimeout(800);
const radios = sp.locator('input[type="radio"]');
const radioCount = await radios.count();
const seenNames = new Set();
for (let i = 0; i < radioCount; i++) {
  const name = await radios.nth(i).getAttribute("name");
  if (name && !seenNames.has(name)) {
    seenNames.add(name);
    await radios.nth(i).check();
  }
}
const textareas = sp.locator('textarea[aria-label^="Your answer"]');
for (let i = 0; i < await textareas.count(); i++)
  await textareas.nth(i).fill(
    "A variable is a name bound to a value in Python, functions group " +
    "reusable code, lists hold ordered items and loops repeat.");
await sp.getByRole("button", { name: /Submit practice answers/ }).click();
check("practice submitted with score",
  await waitText(sp, "correct") && /%/.test(await bodyText(sp)));
text = await bodyText(sp);
const xpAfter = (await api("GET", "/phase07/context", studentToken))
  .json?.stats?.total_xp ?? 0;
check("practice XP awarded via ledger",
  /\+ ?\d+ XP earned/.test(text) || xpAfter > xpBefore,
  `xp ${xpBefore} -> ${xpAfter}`);
await sp.getByText("Practice — not graded").first().scrollIntoViewIfNeeded();
await shot(sp, "practice.png");

/* insights */
await sp.getByRole("tab", { name: /Learning Insights/ }).click();
check("insights visible with evidence",
  await waitText(sp, "Computed from your real")
  && (await bodyText(sp)).includes("Course progress"));
await sp.getByText("Computed from your real").first().scrollIntoViewIfNeeded();
await sp.evaluate(() => window.scrollBy(0, 420));
await shot(sp, "insights.png");

/* assignment guidance allowed (concepts_only) */
await sp.goto(`${BASE}/student/assistant?assignment_id=${assignment.id}` +
              `&course_id=${course.id}`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1200);
text = await bodyText(sp);
check("assignment guidance banner", text.includes("Assignment guidance mode"));
await sendChat(sp, "Explain the concept of variables for my assignment");
check("assignment concept guidance answered with citations",
  await waitText(sp, "name bound to a value"));

/* ------------------------------------------------------------- teacher */
const tctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const tp = await tctx.newPage();
tp.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 200)));
await login(tp, "demo.teacher4@skillbridge.example", "DemoPass123");
await tp.goto(`${BASE}/expert/ai-assistant`, { waitUntil: "networkidle" });
await tp.waitForTimeout(1500);
await tp.getByLabel("Select a course").selectOption(course.id);
await tp.waitForTimeout(1500);
const docTitle = `Smoke Knowledge ${stamp}`;
await tp.getByLabel("Document title (optional)").fill(docTitle);
await tp.getByLabel("Upload knowledge document").setInputFiles({
  name: "smoke-knowledge.txt", mimeType: "text/plain",
  buffer: Buffer.from(
    "Python dictionaries store key value pairs. A dictionary maps each " +
    "unique key to a value, and values are looked up by key in constant " +
    "time. Dictionaries are mutable, so entries can be added, updated " +
    "and removed after creation.") });
check("teacher knowledge doc uploaded + indexed",
  await waitText(tp, docTitle) && /indexed chunks/i.test(await bodyText(tp)));
const docRow = tp.locator("li", { hasText: docTitle }).first();
await docRow.getByRole("button", { name: "Hide from AI" }).click();
check("knowledge doc AI-access toggle off",
  await waitText(tp, "Hidden from AI"));
await tp.locator("li", { hasText: docTitle }).first()
  .getByRole("button", { name: "Make AI accessible" }).click();
await waitText(tp, "AI access updated");
await tp.getByRole("button", { name: /Re-index course content/ }).click();
check("teacher reindex course", await waitText(tp, "re-indexing started"));
text = await bodyText(tp);
check("FAQ aggregate privacy + threshold shape rendered",
  text.includes("Frequently Asked Topics")
  && text.includes("at least 3 students or 5 times")
  && !text.includes("[object Object]"));
check("teacher usage aggregate visible",
  text.includes("AI Usage (this course)") && text.includes("AI requests"));
await tp.evaluate(() => window.scrollTo(0, 0));
await shot(tp, "teacher-ai.png");
/* set policy not_allowed via UI */
const policySelect = tp.getByLabel(`AI policy for ${assignment.title}`);
await policySelect.scrollIntoViewIfNeeded();
await policySelect.selectOption("not_allowed");
await tp.locator("li", { hasText: assignment.title }).first()
  .getByRole("button", { name: "Save policy" }).click();
check("teacher set assignment policy not_allowed",
  await waitText(tp, "Assignment AI policy saved"));

/* student now policy-blocked (403 UI message) */
await sp.goto(`${BASE}/student/assistant?assignment_id=${assignment.id}` +
              `&course_id=${course.id}`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1200);
await sendChat(sp, "Explain variables for this assignment");
await sp.waitForTimeout(2500);
text = await bodyText(sp);
check("policy-blocked chat shows 403 policy message in UI",
  /not allowed by the AI policy/i.test(text) && /not allowed/i.test(text));
const restore = await api("PUT",
  `/phase07/teacher/assignments/${assignment.id}/ai-policy`, teacherToken,
  { policy: "concepts_only" });
check("policy restored to concepts_only (cleanup)", restore.ok);

/* --------------------------------------------------------------- admin */
const actx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const ap = await actx.newPage();
ap.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 200)));
await login(ap, "admin@skillbridge.example", "AdminPass123");
await ap.goto(`${BASE}/admin/ai`, { waitUntil: "networkidle" });
await ap.waitForTimeout(2000);
text = await bodyText(ap);
check("admin AI status/usage/index health, no key shown",
  text.includes("AI Teaching Assistant — Provider Status")
  && text.includes("Not configured")
  && text.includes("Search Index Health")
  && text.includes("Total AI requests")
  && !/sk-[A-Za-z0-9]/.test(text));
await ap.getByRole("button", { name: /Save configuration/ }).click();
check("admin config save (canonical feature keys)",
  await waitText(ap, "AI configuration saved"));
await ap.evaluate(() => window.scrollTo(0, 0));
await shot(ap, "admin-ai.png");
if (cfgBefore?.daily_quota)
  await api("PUT", "/phase07/admin/ai-config", adminToken,
    { daily_quota: cfgBefore.daily_quota });

/* ------------------------------------------------------ mobile + spots */
const mctx = await sctx.browser().newContext(
  { viewport: { width: 390, height: 844 } });
const mp = await mctx.newPage();
/* reuse student session via storage state is complex; login fresh */
await login(mp, "demo.student@skillbridge.example", "DemoPass123");
await mp.goto(`${BASE}/student/assistant`, { waitUntil: "networkidle" });
await mp.waitForTimeout(1800);
const overflow = await mp.evaluate(() =>
  document.documentElement.scrollWidth
  - document.documentElement.clientWidth);
check("mobile 390px assistant, no horizontal overflow", overflow <= 1,
  `overflow=${overflow}px`);
await mp.evaluate(() => window.scrollTo(0, 0));
await shot(mp, "mobile.png");

await sp.goto(`${BASE}/`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1000);
check("regression: landing", /SkillBridge/i.test(await bodyText(sp)));
await sp.goto(`${BASE}/student`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1500);
check("regression: student dashboard",
  (await bodyText(sp)).length > 200 && sp.url().includes("/student"));
await sp.goto(`${BASE}/student/lms`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1500);
text = await bodyText(sp);
check("regression: LMS learning home",
  /Learning|My Courses|Python Basics/i.test(text));
await sp.goto(`${BASE}/student/achievements`, { waitUntil: "networkidle" });
await sp.waitForTimeout(1500);
text = await bodyText(sp);
check("regression: gamification achievements", /XP|Level|Badge/i.test(text));

await browser.close();
const passed = results.filter((r) => r.ok).length;
console.log(`\nPhase07 smoke: ${passed}/${results.length} passed`);
if (passed !== results.length) process.exitCode = 1;
