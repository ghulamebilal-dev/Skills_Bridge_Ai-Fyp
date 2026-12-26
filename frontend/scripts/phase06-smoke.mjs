/** Phase 06 LMS smoke + screenshots.
 * Full workflow through the real UI: teacher creates course/module/2
 * lessons/assignment/quiz/live class and publishes; student enrols free,
 * completes a lesson (XP), submits assignment, passes quiz, discusses;
 * teacher evaluates + marks attendance; student completes the course,
 * downloads the certificate PDF and verifies it publicly. Plus admin LMS,
 * live-class join gating, mobile overflow and Phase 1-5 spot checks.
 * Backend :8000 seeded (EXPOSE_DEV_TOKENS=true, admin
 * admin@skillbridge.example / AdminPass123, demo teacher/student
 * DemoPass123), frontend production build :3000.
 * Usage: node frontend/scripts/phase06-smoke.mjs */
import { firefox, chromium } from "playwright-core";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://127.0.0.1:3000";
const API = process.env.SB_API_URL ?? "http://127.0.0.1:8000/api/v1";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..",
                      "docs", "screenshots", "phase06");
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
const localInput = (d) => {
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` +
    `T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

const stamp = Date.now();
const title = `Smoke LMS Course ${stamp}`;
const assignmentTitle = `Smoke Assignment ${stamp}`;
const quizTitle = `Smoke Quiz ${stamp}`;
const liveTitle = `Smoke Live Class ${stamp}`;
const teacherToken = await apiLogin("demo.teacher1@skillbridge.example", "DemoPass123");
const studentToken = await apiLogin("demo.student@skillbridge.example", "DemoPass123");
check("API logins (teacher/student)", !!teacherToken && !!studentToken);
const xpBefore = (await api("GET", "/lms/dashboard/student", studentToken))
  .json.total_xp;

/* ------------------------------------------------------------- teacher UI */
const tctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const tpage = await tctx.newPage();
tpage.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 200)));
await login(tpage, "demo.teacher1@skillbridge.example", "DemoPass123");
check("teacher login lands on dashboard", tpage.url().includes("/expert"),
  tpage.url());

await tpage.goto(`${BASE}/expert/lms/courses/new`, { waitUntil: "networkidle" });
await tpage.getByLabel("Course title").fill(title);
await tpage.getByLabel("Description").fill(
  "A smoke-test LMS course covering lessons, assignments, quizzes, " +
  "live classes and certificates end to end.");
await tpage.getByLabel("Subject").fill("Programming");
await tpage.getByLabel("Objectives").fill("Complete lessons\nPass the quiz");
await tpage.getByLabel("Prerequisites text").fill("None.");
await tpage.getByRole("button", { name: /Create draft course/ }).click();
await tpage.waitForURL(/\/expert\/lms\/courses\/[0-9a-f-]{36}/, { timeout: 15000 });
const courseId = tpage.url().split("/").pop();
check("teacher created draft course via UI", !!courseId, courseId);
await tpage.waitForTimeout(1200);

/* curriculum: module + 2 lessons */
await tpage.getByLabel("New module title").fill("Smoke Module");
await tpage.getByRole("button", { name: /Add module/ }).click();
await tpage.waitForTimeout(1200);
for (const [lessonTitle, content] of [
  ["Smoke Lesson One", "First smoke lesson content about variables."],
  ["Smoke Lesson Two", "Second smoke lesson content about loops."],
]) {
  if (!(await tpage.getByLabel("Lesson title").isVisible().catch(() => false))) {
    await tpage.locator("summary", { hasText: "Add a lesson" }).first().click();
    await tpage.waitForTimeout(400);
  }
  await tpage.getByLabel("Lesson title").fill(lessonTitle);
  await tpage.getByLabel("Lesson content").fill(content);
  await tpage.getByRole("button", { name: /Add lesson/ }).click();
  await tpage.waitForTimeout(1200);
}
let text = await bodyText(tpage);
check("module + 2 lessons built",
  text.includes("Smoke Module") && text.includes("Smoke Lesson One")
  && text.includes("Smoke Lesson Two"));

/* assignment */
await tpage.getByRole("tab", { name: "Assignments" }).click();
await tpage.waitForTimeout(800);
await tpage.getByLabel("Assignment title").fill(assignmentTitle);
await tpage.getByLabel("Assignment deadline")
  .fill(localInput(new Date(Date.now() + 7 * 86400e3)));
await tpage.getByLabel("Max marks").fill("20");
await tpage.getByLabel("Assignment instructions")
  .fill("Write a short paragraph about variables.");
await tpage.getByRole("button", { name: /Create assignment/ }).click();
await tpage.waitForTimeout(1200);
text = await bodyText(tpage);
check("assignment created + published",
  text.includes(assignmentTitle) && text.includes("Published"));

/* quiz: MCQ + true/false */
await tpage.getByRole("tab", { name: "Quizzes" }).click();
await tpage.waitForTimeout(800);
await tpage.getByLabel("Quiz title").fill(quizTitle);
await tpage.getByLabel("Question 1 prompt").fill("Which value is a number?");
await tpage.getByLabel("Options, one per line").fill("Alpha\n42\nGamma");
await tpage.getByLabel("Correct option number").fill("2");
await tpage.getByRole("button", { name: /Add question/ }).click();
await tpage.getByLabel("Question 2 prompt").fill("Loops repeat code.");
await tpage.locator("select[aria-label='Question type']").nth(1)
  .selectOption("true_false");
await tpage.getByRole("button", { name: "Create quiz", exact: true }).click();
await tpage.waitForTimeout(1500);
text = await bodyText(tpage);
check("quiz created (MCQ + true/false)", text.includes(quizTitle));

/* live class in 2 days (join gating) */
await tpage.getByRole("tab", { name: "Live Classes" }).click();
await tpage.waitForTimeout(800);
await tpage.getByLabel("Live class title").fill(liveTitle);
await tpage.getByLabel("Live class start")
  .fill(localInput(new Date(Date.now() + 2 * 86400e3)));
await tpage.getByLabel("Participant meeting URL")
  .fill("https://meet.google.com/smoke-lms-class");
await tpage.getByRole("button", { name: /Schedule live class/ }).click();
await tpage.waitForTimeout(1500);
text = await bodyText(tpage);
check("live class scheduled (external link)",
  text.includes(liveTitle));

/* publish */
await tpage.getByRole("button", { name: /Publish course/ }).click();
await tpage.waitForTimeout(1800);
text = await bodyText(tpage);
check("course published", /published/i.test(text)
  && text.includes("students can now enrol"));
await tpage.goto(`${BASE}/expert/lms`, { waitUntil: "networkidle" });
await tpage.waitForTimeout(1200);
await shot(tpage, "teacher-course-management.png");
text = await bodyText(tpage);
check("teacher course management lists course", text.includes(title));

/* ------------------------------------------------------------- student UI */
const sctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const spage = await sctx.newPage();
spage.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 200)));
await login(spage, "demo.student@skillbridge.example", "DemoPass123");
check("student login lands on dashboard", spage.url().includes("/student"),
  spage.url());

await spage.goto(`${BASE}/student/lms/catalog`, { waitUntil: "networkidle" });
await spage.getByLabel("Search courses").fill(title);
await spage.waitForTimeout(1500);
await shot(spage, "catalog.png");
text = await bodyText(spage);
check("catalog search finds published course", text.includes(title));
await spage.getByRole("link", { name: title }).first().click();
await spage.waitForTimeout(1500);
await shot(spage, "course-detail.png");
text = await bodyText(spage);
check("course detail shows curriculum + enrol",
  text.includes("Smoke Lesson One") && text.includes("Enrol free"));
await spage.getByRole("button", { name: /Enrol free/ }).click();
await spage.waitForTimeout(1800);
text = await bodyText(spage);
check("student enrolled free", text.includes("Enrolled successfully"));

await spage.getByRole("link", { name: /Continue learning/ }).click();
await spage.waitForTimeout(1800);
await shot(spage, "player.png");
text = await bodyText(spage);
check("player shows lesson + curriculum",
  text.includes("Smoke Lesson One") && text.includes("Curriculum"));
await spage.getByRole("button", { name: /Mark complete/ }).click();
await spage.waitForTimeout(1800);
text = await bodyText(spage);
check("lesson complete awards XP (toast/state)",
  text.includes("Lesson marked complete") && text.includes("+20 XP"));

/* notes + discussion post/reply */
await spage.getByRole("tab", { name: "Notes" }).click();
await spage.getByLabel("Lesson notes").fill("Smoke note: variables bind names.");
await spage.getByRole("button", { name: /Save note/ }).click();
await spage.waitForTimeout(1000);
text = await bodyText(spage);
check("lesson note saved", text.includes("Note saved"));
await spage.getByRole("tab", { name: "Discussion" }).click();
await spage.waitForTimeout(1000);
await spage.getByLabel("Discussion title").fill("Smoke discussion");
await spage.getByLabel("Discussion body").fill("How do variables work?");
await spage.getByRole("button", { name: /Post discussion/ }).click();
await spage.waitForTimeout(1500);
text = await bodyText(spage);
check("discussion thread posted", text.includes("Smoke discussion"));
await spage.getByRole("button", { name: /Replies/ }).first().click();
await spage.waitForTimeout(1000);
await spage.getByLabel("Write a reply").fill("They bind a name to a value.");
await spage.getByRole("button", { name: "Reply", exact: true }).click();
await spage.waitForTimeout(1500);
text = await bodyText(spage);
check("discussion reply posted", text.includes("bind a name to a value"));

/* assignment submit */
await spage.goto(`${BASE}/student/lms/assignments`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1200);
await shot(spage, "assignments.png");
await spage.getByRole("link", { name: assignmentTitle }).click();
await spage.waitForTimeout(1200);
await spage.getByLabel("Your answer (text)")
  .fill("Variables bind names to values in a program.");
await spage.getByRole("button", { name: /Submit assignment/ }).click();
await spage.waitForTimeout(1800);
text = await bodyText(spage);
check("assignment submitted", text.includes("Submission saved"));

/* quiz attempt pass */
await spage.goto(`${BASE}/student/lms/quizzes`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1500);
await spage.getByRole("link", { name: quizTitle }).click();
await spage.waitForTimeout(1200);
await spage.getByRole("button", { name: /Start attempt/ }).click();
await spage.waitForTimeout(1200);
await spage.getByRole("radio", { name: "42", exact: true }).check();
await spage.getByRole("button", { name: /Next/ }).click();
await spage.getByRole("radio", { name: "True", exact: true }).check();
await shot(spage, "quiz.png");
await spage.getByRole("button", { name: "Submit quiz" }).click();
await spage.getByRole("button", { name: /Yes, submit/ }).click();
await spage.waitForTimeout(2000);
text = await bodyText(spage);
check("quiz attempt passed with result",
  text.includes("Passed") && text.includes("100%"));

/* live classes gating */
await spage.goto(`${BASE}/student/lms/live-classes`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1500);
await shot(spage, "live-classes.png");
text = await bodyText(spage);
check("live class join gating (opens 15 min before)",
  text.includes(liveTitle) && text.includes("Join opens")
  && text.includes("never marks attendance"));

/* ------------------------------------------- teacher evaluates + attendance */
await tpage.goto(`${BASE}/expert/lms/courses/${courseId}`,
  { waitUntil: "networkidle" });
await tpage.waitForTimeout(1200);
await tpage.getByRole("tab", { name: "Assignments" }).click();
await tpage.waitForTimeout(1000);
await tpage.getByRole("button", { name: "Submissions" }).click();
await tpage.waitForTimeout(1500);
await tpage.getByLabel("Marks", { exact: true }).fill("18");
await tpage.getByLabel("Feedback").fill("Great work.");
await tpage.getByRole("button", { name: "Evaluate", exact: true }).click();
await tpage.waitForTimeout(1800);
text = await bodyText(tpage);
check("teacher evaluated submission", text.includes("Marks 18 / 20"));

await tpage.getByRole("tab", { name: "Live Classes" }).click();
await tpage.waitForTimeout(1000);
await tpage.getByRole("button", { name: /Attendance roster/ }).click();
await tpage.waitForTimeout(1500);
await tpage.getByRole("button", { name: /Mark all present/ }).click();
await tpage.getByRole("button", { name: /Save attendance/ }).click();
await tpage.waitForTimeout(1800);
text = await bodyText(tpage);
check("teacher marked attendance", text.includes("Attendance saved"));

/* -------------------------------- student sees marks, completes, certificate */
await spage.goto(`${BASE}/student/lms/assignments`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1200);
await spage.getByRole("link", { name: assignmentTitle }).click();
await spage.waitForTimeout(1500);
text = await bodyText(spage);
check("student sees marks + feedback",
  text.includes("Marks: 18 / 20") && text.includes("Great work"));

await spage.goto(`${BASE}/student/lms/courses/${courseId}/learn`,
  { waitUntil: "networkidle" });
await spage.waitForTimeout(1800);
await spage.getByRole("button", { name: /Smoke Lesson Two/ }).click();
await spage.waitForTimeout(800);
await spage.getByRole("button", { name: /Mark complete/ }).click();
await spage.waitForTimeout(2200);
text = await bodyText(spage);
check("course completion state in player",
  text.includes("Course complete") || text.includes("certificate"));

await spage.goto(`${BASE}/student/lms/certificates`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1800);
await shot(spage, "certificates.png");
text = await bodyText(spage);
const certMatch = text.match(/SB-[A-Z0-9]+/);
check("certificate appears for completed course",
  text.includes(title) && !!certMatch, certMatch?.[0] ?? "no id");
const downloadPromise = spage.waitForEvent("download", { timeout: 15000 });
await spage.getByRole("button", { name: /Download PDF/ }).first().click();
const download = await downloadPromise;
const dlPath = path.join(OUT, "certificate-download.pdf");
await download.saveAs(dlPath);
check("certificate PDF downloads", download.suggestedFilename().endsWith(".pdf"),
  download.suggestedFilename());

const vpage = await (await browser.newContext()).newPage();
await vpage.goto(`${BASE}/verify-certificate/${certMatch[0]}`,
  { waitUntil: "networkidle" });
await vpage.waitForTimeout(1500);
text = await bodyText(vpage);
check("public certificate verification valid",
  text.includes("Valid certificate") && text.includes(title));
await vpage.goto(`${BASE}/verify-certificate/SB-INVALID000`,
  { waitUntil: "networkidle" });
await vpage.waitForTimeout(1200);
text = await bodyText(vpage);
check("public verification invalid state",
  text.includes("not found") || text.includes("cannot be confirmed"));

/* LMS home + XP proof */
await spage.goto(`${BASE}/student/lms`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1800);
await shot(spage, "student-lms-home.png");
text = await bodyText(spage);
check("student LMS home sections",
  /continue learning/i.test(text) && text.includes("My Courses")
  && text.includes("Upcoming Live Classes")
  && text.includes("Pending Assignments")
  && text.includes("Attendance Overview"));
const xpAfter = (await api("GET", "/lms/dashboard/student", studentToken))
  .json.total_xp;
check("XP increased across workflow", xpAfter > xpBefore,
  `${xpBefore} -> ${xpAfter}`);

/* ------------------------------------------------------------------- admin */
const actx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const apage = await actx.newPage();
await login(apage, "admin@skillbridge.example", "AdminPass123");
await apage.goto(`${BASE}/admin/lms`, { waitUntil: "networkidle" });
await apage.waitForTimeout(1800);
await shot(apage, "admin-lms.png");
text = await bodyText(apage);
check("admin LMS management overview",
  text.includes("Review queue") && text.includes("Reported content")
  && text.includes("moderation is"));
await apage.getByRole("tab", { name: "Categories" }).click();
await apage.waitForTimeout(1200);
text = await bodyText(apage);
check("admin categories CRUD surface", text.includes("Programming"));

/* ------------------------------------------------- mobile + Phase 1-5 spots */
const mctx = await browser.newContext({
  viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
const mpage = await mctx.newPage();
await login(mpage, "demo.student@skillbridge.example", "DemoPass123");
await mpage.goto(`${BASE}/student/lms`, { waitUntil: "networkidle" });
await mpage.waitForTimeout(1800);
await shot(mpage, "mobile.png");
const overflow = await mpage.evaluate(() =>
  document.documentElement.scrollWidth - document.documentElement.clientWidth);
check("mobile LMS home no horizontal overflow", overflow <= 1,
  `overflow=${overflow}px`);

await spage.goto(`${BASE}/`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1000);
text = await bodyText(spage);
check("regression: landing", /SkillBridge/.test(text));
await spage.goto(`${BASE}/student`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1800);
text = await bodyText(spage);
check("regression: student dashboard + LMS section",
  text.includes("My Learning (LMS)"));
await spage.goto(`${BASE}/student/achievements`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1800);
text = await bodyText(spage);
check("regression: achievements", /Achievements|Your Level/.test(text));
await spage.goto(`${BASE}/student/recommendations`, { waitUntil: "networkidle" });
await spage.waitForTimeout(1800);
text = await bodyText(spage);
check("regression: recommendations", /Recommend/.test(text));

await browser.close();
const passed = results.filter((r) => r.ok).length;
console.log(`\nPhase 06 smoke: ${passed}/${results.length} passed`);
if (passed !== results.length) process.exitCode = 1;
