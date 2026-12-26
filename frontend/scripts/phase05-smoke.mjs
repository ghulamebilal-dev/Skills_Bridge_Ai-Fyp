/** Phase 05 smoke + screenshots: gamification dashboard, badges,
 * challenges, leaderboard opt-in, rewards, XP history, levels, admin
 * gamification (create challenge -> student sees it), dashboard summary,
 * legacy redirects and mobile overflow.
 * Backend :8000 seeded (EXPOSE_DEV_TOKENS=true, admin
 * admin@skillbridge.example / AdminPass123), frontend prod :3000.
 * Student journey setup is driven via API; assessment correct answers are
 * read from the seed SQLite DB (SB_DB_PATH) by this harness only.
 * Usage: SB_DB_PATH=/tmp/sb05.db node frontend/scripts/phase05-smoke.mjs */
import { firefox, chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://localhost:3000";
const API = process.env.SB_API_URL ?? "http://127.0.0.1:8000/api/v1";
const DB = process.env.SB_DB_PATH ?? "/tmp/sb05.db";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..",
                      "docs", "screenshots", "phase05");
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

async function makeStudent(label) {
  const email = `smoke05-${label}-${Date.now()}@test.example`;
  const reg = await api("POST", "/auth/register", null,
    { email, password: "SmokePass123", full_name: `Smoke ${label}`,
      role: "STUDENT" });
  const token = reg.json.access_token;
  if (reg.json.dev_email_verification_token) {
    await api("POST", "/auth/verify-email", null,
      { token: reg.json.dev_email_verification_token });
  }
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
  while (att.current_question) {
    const q = att.current_question;
    att = (await api("POST", "/phase03/assessment/answer", token,
      { question_id: q.id, selected_option_index: correctIndex(q.id) })).json;
  }
  const sub = await api("POST", "/phase03/assessment/submit", token);
  check("phase03 journey setup (assessment submitted)", sub.ok,
    `score=${sub.json?.score_percent}`);
  const pathRes = await api("POST", "/phase04/learning-path/generate", token, {});
  const milestones = pathRes.json?.milestones ?? [];
  if (milestones[0]) {
    await api("PATCH", `/phase04/learning-path/milestones/${milestones[0].id}`,
      token, { status: "COMPLETED" });
  }
  check("learning path generated + milestone completed",
    pathRes.ok && milestones.length > 0, `milestones=${milestones.length}`);
  return { email, token };
}

const student = await makeStudent("Journey");
const dash = await api("GET", "/phase05/dashboard", student.token);
check("phase05 dashboard API (XP, level, challenges, badges)",
  dash.ok && dash.json.total_xp > 0 && dash.json.level.level >= 1 &&
  dash.json.active_challenges.length > 0 && dash.json.badges_total > 0,
  `xp=${dash.json?.total_xp} level=${dash.json?.level?.level} ` +
  `badges=${dash.json?.badges_earned}/${dash.json?.badges_total} ` +
  `challenges=${dash.json?.active_challenges?.length}`);

const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const page = await ctx.newPage();
page.on("pageerror", (e) => console.log("PAGEERROR", e.message.slice(0, 300)));
const login = async (p, email, password) => {
  await p.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  await p.fill("#email", email);
  await p.fill("#password", password);
  await p.click('button[type="submit"]');
  await p.waitForTimeout(1500);
  // Privileged roles (admin) get an inline 2FA step; in dev mode the code
  // is auto-filled by the login page (EXPOSE_DEV_TOKENS=true).
  if (await p.locator("#code").count()) {
    await p.click('button[type="submit"]');
    await p.waitForTimeout(1500);
  }
  await p.waitForTimeout(1000);
};
await login(page, student.email, "SmokePass123");

/* Gamification dashboard */
await page.goto(`${BASE}/student/achievements`, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
let body = await page.locator("body").innerText();
check("gamification dashboard sections",
  body.includes("Welcome back") && body.includes("Your Level") &&
  body.includes("Total XP") && body.includes("Learning Streak") &&
  body.includes("Your Achievements") && body.includes("Active Challenges") &&
  body.includes("Leaderboard") &&
  body.includes("Rewards & Progress Analytics") &&
  body.includes("View Level Benefits"));
check("sidebar gamification nav",
  body.includes("Challenges") && body.includes("Leaderboard") &&
  body.includes("Rewards") && body.includes("Learn More, Achieve More"));
await page.locator('button:has-text("30D")').first().click();
await page.waitForTimeout(600);
await page.locator('button:has-text("Monthly")').first().click();
await page.waitForTimeout(900);
check("analytics 30D + leaderboard monthly toggles",
  (await page.locator("body").innerText()).includes("Badges by category"));
/* Study session start/end */
await page.locator('button:has-text("Start study session")').first().click();
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("study session starts with timer", body.includes("End session"));
await page.locator('button:has-text("End session")').first().click();
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("study session ends with result", body.includes("Session ended"));
await shot(page, "01-gamification-dashboard.png", true);

/* Badges */
await page.goto(`${BASE}/student/achievements/badges`,
  { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("badges page earned/locked + progress",
  body.includes("All Badges") && body.includes("Earned (") &&
  body.includes("Locked ("));
const streaksTab = page.locator('button[role="tab"]:has-text("Streaks")').first();
if (await streaksTab.count()) {
  await streaksTab.click();
  await page.waitForTimeout(600);
  check("badge category filter",
    (await page.locator("body").innerText()).includes("Streak"));
  await page.locator('button[role="tab"]:has-text("All")').first().click();
  await page.waitForTimeout(600);
}
await shot(page, "02-badges.png", true);

/* Challenges */
await page.goto(`${BASE}/student/challenges`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("challenges daily tab + history section",
  body.includes("Daily") && body.includes("Completed & Past Challenges") &&
  body.includes("XP"));
await page.locator('button[role="tab"]:has-text("Weekly")').first().click();
await page.waitForTimeout(700);
check("challenges weekly tab",
  (await page.locator("body").innerText()).toLowerCase().includes("week"));
await shot(page, "03-challenges.png", true);

/* Leaderboard + opt-in */
await page.goto(`${BASE}/student/leaderboard`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("leaderboard private self rank + privacy settings",
  body.includes("Your rank") && body.includes("Privacy & Gamification Settings") &&
  body.includes("Show me on public leaderboards"));
const optIn = page.locator('label:has-text("Show me on public leaderboards") input[type="checkbox"]').first();
await optIn.check();
await page.locator('button:has-text("Save settings")').first().click();
await page.waitForTimeout(1500);
body = await page.locator("body").innerText();
check("leaderboard opt-in saved + visible",
  body.includes("Gamification settings saved") &&
  body.includes("visible on the public board"));
await page.locator('button[role="tab"]:has-text("Subject")').first().click();
await page.waitForTimeout(900);
check("leaderboard subject tab",
  (await page.locator("body").innerText()).includes("Subject"));
await page.locator('button[role="tab"]:has-text("Weekly")').first().click();
await page.waitForTimeout(900);
await shot(page, "04-leaderboard.png", true);

/* Rewards */
await page.goto(`${BASE}/student/rewards`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("rewards unlocked/locked sections",
  body.includes("Unlocked Rewards") && body.includes("Locked Rewards") &&
  body.includes("How to unlock"));
const equipBtn = page.locator('button:has-text("Equip")').first();
if (await equipBtn.count()) {
  await equipBtn.click();
  await page.waitForTimeout(1200);
  check("equip reward", (await page.locator("body").innerText())
    .includes("Equipped"));
} else {
  check("equip reward (none unlocked yet at this XP — locked hints shown)",
    body.includes("Locked"));
}
await shot(page, "05-rewards.png", true);

/* XP history + levels */
await page.goto(`${BASE}/student/xp-history`, { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
body = await page.locator("body").innerText();
check("xp history ledger entries",
  body.includes("XP History") && body.includes("+") && body.includes("XP"));
await shot(page, "06-xp-history.png", true);
await page.goto(`${BASE}/student/levels`, { waitUntil: "networkidle" });
await page.waitForTimeout(1000);
body = await page.locator("body").innerText();
check("levels page thresholds + current highlighted",
  body.includes("All Levels & Benefits") && body.includes("Current level") &&
  body.includes("Rising Expert"));

/* Legacy redirects */
await page.goto(`${BASE}/gamification`, { waitUntil: "networkidle" });
check("legacy /gamification redirects to achievements",
  page.url().includes("/student/achievements"), page.url());
await page.goto(`${BASE}/rewards`, { waitUntil: "networkidle" });
check("legacy /rewards redirects to student rewards",
  page.url().includes("/student/rewards"), page.url());

/* Student dashboard integration */
await page.goto(`${BASE}/student`, { waitUntil: "networkidle" });
await page.waitForTimeout(1800);
body = await page.locator("body").innerText();
check("student dashboard gamification summary",
  body.includes("Your Gamification") && body.includes("Learning streak") &&
  body.includes("Badges earned"));
await shot(page, "08-student-dashboard.png", true);

/* Admin gamification + create challenge */
const adminLogin = await api("POST", "/auth/login", null,
  { email: "admin@skillbridge.example", password: "AdminPass123" });
check("admin login (API)", adminLogin.ok, String(adminLogin.status));
const actx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const apage = await actx.newPage();
apage.on("pageerror", (e) => console.log("PAGEERROR(admin)", e.message.slice(0, 300)));
await login(apage, "admin@skillbridge.example", "AdminPass123");
await apage.goto(`${BASE}/admin/gamification`, { waitUntil: "networkidle" });
await apage.waitForTimeout(1800);
body = await apage.locator("body").innerText();
check("admin gamification analytics + config sections",
  body.includes("Total XP Awarded") && body.includes("XP Configuration") &&
  body.includes("Levels") && body.includes("Badges") &&
  body.includes("Challenges") && body.includes("Rewards") &&
  body.includes("Recent XP Activity"));
const stamp = Date.now();
const title = `Smoke Focus Challenge ${stamp}`;
await apage.locator('label:has-text("Code (unique)") input').nth(1)
  .fill(`smoke_focus_${stamp}`);
await apage.locator('label:has-text("Title") input').first().fill(title);
await apage.locator('label:has-text("Description") input').nth(1)
  .fill("Complete 2 learning activities today (smoke test challenge).");
await apage.locator('button:has-text("Create challenge")').first().click();
await apage.waitForTimeout(1800);
body = await apage.locator("body").innerText();
check("admin creates challenge", body.includes(title) &&
  body.includes("created"), title);
await shot(apage, "07-admin-gamification.png", true);

/* Student sees the new challenge */
await page.goto(`${BASE}/student/challenges`, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
body = await page.locator("body").innerText();
check("student sees admin-created challenge", body.includes(title));

/* Mobile */
const mctx = await browser.newContext({ viewport: { width: 420, height: 900 } });
const mpage = await mctx.newPage();
await login(mpage, student.email, "SmokePass123");
await mpage.goto(`${BASE}/student/achievements`, { waitUntil: "networkidle" });
await mpage.waitForTimeout(1500);
body = await mpage.locator("body").innerText();
check("mobile gamification dashboard", body.includes("Welcome back") &&
  body.includes("Your Level"));
const overflow = await mpage.evaluate(() =>
  document.documentElement.scrollWidth > document.documentElement.clientWidth + 2);
check("mobile no horizontal overflow", !overflow);
await shot(mpage, "09-mobile.png");

await browser.close();
const passed = results.filter((r) => r.ok).length;
console.log(`\nPhase05 smoke: ${passed}/${results.length} passed`);
if (passed !== results.length) process.exitCode = 1;
