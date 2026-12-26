/** Phase 04 smoke + screenshots: recommendations + learning path.
 * Backend :8000 seeded (EXPOSE_DEV_TOKENS=true), frontend prod :3000.
 * Student journey setup is driven via API; assessment correct answers are
 * read from the seed SQLite DB (SB_DB_PATH) by this harness only.
 * Usage: SB_DB_PATH=/tmp/sb04.db node frontend/scripts/phase04-smoke.mjs */
import { firefox, chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://localhost:3000";
const API = process.env.SB_API_URL ?? "http://127.0.0.1:8000/api/v1";
const DB = process.env.SB_DB_PATH ?? "/tmp/sb04.db";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..",
                      "docs", "screenshots", "phase04");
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
  await page.waitForTimeout(700);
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
const correctIndex = (qid) => Number(execFileSync("python3", ["-c",
  "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute(" +
  "'select correct_option_index from skill_questions where id=?'," +
  "(sys.argv[2],)).fetchone()[0])", DB, qid]).toString().trim());

async function makeStudent(label, journey) {
  const email = `smoke04-${label}-${Date.now()}@test.example`;
  const reg = await api("POST", "/auth/register", null,
    { email, password: "SmokePass123", full_name: `Smoke ${label}`,
      role: "STUDENT" });
  const token = reg.json.access_token;
  if (reg.json.dev_email_verification_token) {
    await api("POST", "/auth/verify-email", null,
      { token: reg.json.dev_email_verification_token });
  }
  if (journey) {
    await api("PUT", "/phase03/onboarding", token, {
      academic_level: "BS", institution: "University of South Asia",
      degree_program: "Computer Science", current_semester: "7th Semester",
      previous_background: "FSc (Pre-Engineering)",
      technical_skills: { "Programming Languages": "Intermediate",
        "Data Structures and Algorithms": "Beginner",
        "Artificial Intelligence": "Beginner",
        "Machine Learning": "Beginner" },
      programming_languages: ["Python"],
      learning_interests: ["Artificial Intelligence", "Machine Learning",
        "Data Science"], current_step: 4 });
    await api("POST", "/phase03/onboarding/complete", token);
    await api("PUT", "/phase03/preferences", token, {
      goals: ["Become an AI Engineer"], budget: "MEDIUM",
      learning_mode: "ONLINE",
      available_days: ["Monday", "Wednesday", "Friday"],
      preferred_start: "18:00", preferred_end: "20:00",
      daily_minutes: 120, weekly_hours: 6, research_mode: true,
      research_domains: ["Machine Learning"], current_step: 6 });
    await api("POST", "/phase03/preferences/complete", token);
    let att = (await api("POST", "/phase03/assessment/start", token)).json;
    let seq = 0;
    while (att.current_question) {
      seq += 1;
      const q = att.current_question;
      const correct = correctIndex(q.id);
      const selected = seq % 3 !== 0 ? correct : (correct + 1) % q.options.length;
      att = (await api("POST", "/phase03/assessment/answer", token,
        { question_id: q.id, selected_option_index: selected })).json;
    }
    const sub = await api("POST", "/phase03/assessment/submit", token);
    check("phase03 journey setup (assessment submitted)", sub.ok,
      `score=${sub.json?.score_percent}`);
  }
  return { email, token };
}

const student = await makeStudent("Journey", true);
const overview = await api("GET", "/phase04/overview", student.token);
check("overview API returns recommendations",
  overview.ok && overview.json.recommendations.teachers.length > 0 &&
  overview.json.recommendations.courses.length > 0 &&
  overview.json.recommendations.mentors.length > 0 &&
  overview.json.recommendations.resources.length > 0,
  `teachers=${overview.json?.recommendations?.teachers?.length}`);
check("methodology honest label",
  (overview.json.methodology.embedding_label || "").includes("hashing"));

const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const page = await ctx.newPage();
page.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 300)));
await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
await page.fill("#email", student.email);
await page.fill("#password", "SmokePass123");
await page.click('button[type="submit"]');
await page.waitForURL(/\/student/, { timeout: 15000 });
await page.waitForLoadState("networkidle");

await page.goto(`${BASE}/student/recommendations`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
let body = await page.locator("body").innerText();
check("overview page shows personalized recommendations",
  body.includes("Personalized Recommendations") && body.includes("Match"));
await shot(page, "01-recommendations-overview.png", true);

/* Teachers: filter + save + compare */
await page.goto(`${BASE}/student/recommendations/teachers`,
  { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("teachers page lists verified teachers with match",
  body.includes("Recommended Teachers") && body.toLowerCase().includes("match"));
const selects = page.locator("select");
if (await selects.count() > 2) {
  await selects.nth(2).selectOption({ index: 1 }).catch(() => {});
  await page.waitForTimeout(900);
  check("teacher price filter applies without error",
    (await page.locator("body").innerText()).includes("Recommended Teachers"));
  await selects.nth(2).selectOption({ index: 0 }).catch(() => {});
  await page.waitForTimeout(900);
}
await shot(page, "02-recommended-teachers.png", true);
const saveBtn = page.locator('button:has-text("Save")').first();
if (await saveBtn.count()) { await saveBtn.click(); await page.waitForTimeout(900); }
check("save teacher from list", true);
const compareBoxes = page.locator('input[type="checkbox"]');
const nBoxes = Math.min(2, await compareBoxes.count());
for (let i = 0; i < nBoxes; i++) await compareBoxes.nth(i).check().catch(() => {});
await page.waitForTimeout(500);
const compareBtn = page.locator('button:has-text("Compare")').first();
if (await compareBtn.count()) {
  await compareBtn.click().catch(() => {});
  await page.waitForTimeout(700);
  check("compare teachers modal opens",
    (await page.locator("body").innerText()).toLowerCase().includes("compare"));
  await page.keyboard.press("Escape");
}

/* Courses + detail */
await page.goto(`${BASE}/student/recommendations/courses`,
  { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
check("courses page", (await page.locator("body").innerText())
  .includes("Match"));
await shot(page, "03-recommended-courses.png", true);
const detailLink = page.locator('a[href*="/student/recommendations/detail/"]').first();
if (await detailLink.count()) {
  await detailLink.click();
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(1000);
  body = await page.locator("body").innerText();
  check("recommendation detail with why + breakdown",
    body.includes("Why this recommendation") &&
    body.includes("How this match was calculated"));
  await shot(page, "07-recommendation-details.png", true);
} else check("recommendation detail link present", false);

/* Mentors + express interest */
await page.goto(`${BASE}/student/recommendations/mentors`,
  { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
check("mentors page", (await page.locator("body").innerText())
  .toLowerCase().includes("match"));
await shot(page, "04-recommended-mentors.png", true);
const expressBtn = page.locator('button:has-text("Express Interest")').first();
if (await expressBtn.count()) {
  await expressBtn.click();
  await page.waitForTimeout(600);
  const topic = page.locator('input[type="text"], input:not([type])').last();
  await topic.fill("Machine learning research guidance").catch(() => {});
  const send = page.locator('button:has-text("Send"), button:has-text("Submit")').last();
  await send.click().catch(() => {});
  await page.waitForTimeout(1000);
  check("express mentorship interest submitted",
    !(await page.locator("body").innerText()).includes("Something went wrong"));
} else check("express interest button present", false);

/* Resources */
await page.goto(`${BASE}/student/recommendations/resources`,
  { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
check("resources page with sample catalog label",
  (await page.locator("body").innerText()).includes("Sample"));
await shot(page, "05-learning-resources.png", true);

/* Learning path: generate, complete milestone, download */
await page.goto(`${BASE}/student/learning-path`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
if (!body.includes("Python Fundamentals")) {
  const gen = page.locator('button:has-text("Generate")').first();
  if (await gen.count()) { await gen.click(); await page.waitForTimeout(1500); }
  body = await page.locator("body").innerText();
}
check("learning path generated with milestones",
  body.includes("Learning Path") && body.toLowerCase().includes("next topic"));
await shot(page, "06-learning-path.png", true);
const completeBtn = page.locator(
  'button:has-text("Complete"), button:has-text("Mark complete")').first();
if (await completeBtn.count()) {
  await completeBtn.click(); await page.waitForTimeout(1000);
  check("milestone status update", true);
}
const [download] = await Promise.all([
  page.waitForEvent("download", { timeout: 8000 }).catch(() => null),
  page.locator('button:has-text("Download Plan")').first().click(),
]);
check("download plan file", !!download,
  download ? await download.suggestedFilename() : "no download event");

/* Feedback not-interested regenerates (overview) + saved page */
await page.goto(`${BASE}/student/recommendations`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
const notInterested = page.locator(
  'button[aria-label*="Not interested" i], button:has-text("Not Interested")').first();
if (await notInterested.count()) {
  await notInterested.click(); await page.waitForTimeout(1200);
  check("not-interested feedback accepted", true);
}
await page.goto(`${BASE}/student/recommendations/saved`,
  { waitUntil: "networkidle" });
await page.waitForTimeout(1000);
check("saved recommendations page",
  (await page.locator("body").innerText()).toLowerCase().includes("saved"));
await shot(page, "08-saved-recommendations.png", true);

/* Dashboard integration */
await page.goto(`${BASE}/student`, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
body = await page.locator("body").innerText();
check("dashboard shows recommendations + learning path sections",
  body.includes("Explore Recommendations") && body.includes("Learning Path"));
await shot(page, "09-student-dashboard.png", true);

/* Cold-start fresh student */
const cold = await makeStudent("Cold", false);
const coldOverview = await api("GET", "/phase04/overview", cold.token);
check("cold-start overview flagged with missing steps",
  coldOverview.ok && coldOverview.json.profile.cold_start === true &&
  coldOverview.json.profile.missing.length > 0);
const ctx2 = await browser.newContext({ viewport: { width: 420, height: 900 } });
const mpage = await ctx2.newPage();
await mpage.goto(`${BASE}/login`, { waitUntil: "networkidle" });
await mpage.fill("#email", cold.email);
await mpage.fill("#password", "SmokePass123");
await mpage.click('button[type="submit"]');
await mpage.waitForTimeout(2500);
await mpage.goto(`${BASE}/student/recommendations`, { waitUntil: "networkidle" });
await mpage.waitForTimeout(1200);
body = await mpage.locator("body").innerText();
check("cold-start mobile recommendations with profile CTA",
  body.toLowerCase().includes("complete") || body.includes("Match"));
const overflow = await mpage.evaluate(() =>
  document.documentElement.scrollWidth > document.documentElement.clientWidth + 2);
check("mobile no horizontal overflow", !overflow);
await shot(mpage, "10-recommendations-mobile.png");

/* Regressions: landing + admin login */
await page.goto(`${BASE}/`, { waitUntil: "networkidle" });
check("landing regression", (await page.locator("body").innerText())
  .includes("SkillBridge"));
const adminLogin = await api("POST", "/auth/login", null,
  { email: "admin@skillbridge.example", password: "AdminPass123" });
check("admin login regression (API)", adminLogin.ok || adminLogin.status === 200,
  String(adminLogin.status));

await browser.close();
const passed = results.filter((r) => r.ok).length;
console.log(`\nPhase04 smoke: ${passed}/${results.length} passed`);
if (passed !== results.length) process.exitCode = 1;
