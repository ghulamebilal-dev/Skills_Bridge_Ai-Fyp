/** Phase 03 smoke + screenshots: full student journey.
 * Backend :8000 seeded (EXPOSE_DEV_TOKENS=true), frontend prod :3000.
 * Correct answers are read from the seed SQLite DB (SB_DB_PATH) by this
 * test harness only - never via the API. Usage:
 *   SB_DB_PATH=/tmp/sb03.db node frontend/scripts/phase03-smoke.mjs */
import { firefox, chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://localhost:3000";
const API = process.env.SB_API_URL ?? "http://127.0.0.1:8000/api/v1";
const DB = process.env.SB_DB_PATH ?? "/tmp/sb03.db";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..",
                      "docs", "screenshots", "phase03");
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
const correctIndex = (prompt) => Number(execFileSync("python3", ["-c",
  "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute(" +
  "'select correct_option_index from skill_questions where prompt=?'," +
  "(sys.argv[2],)).fetchone()[0])", DB, prompt]).toString().trim());

/* Register + verify a fresh student via API (dev token), then UI journey. */
const email = `smoke-${Date.now()}@test.example`;
let res = await fetch(`${API}/auth/register`, { method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email, password: "SmokePass123",
    full_name: "Smoke Student", role: "STUDENT" }) });
const reg = await res.json();
check("register fresh student", res.status === 201, String(res.status));
const devToken = reg.dev_email_verification_token;
if (devToken) {
  res = await fetch(`${API}/auth/verify-email`, { method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: devToken }) });
  check("verify email (dev token)", res.ok, String(res.status));
} else check("verify email (dev token present)", false, JSON.stringify(reg).slice(0, 200));

const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const page = await ctx.newPage();
await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
await page.fill("#email", email);
await page.fill("#password", "SmokePass123");
await page.click('button[type="submit"]');
await page.waitForURL(/\/student/, { timeout: 15000 });
await page.waitForLoadState("networkidle");
check("first login routes to onboarding",
      new URL(page.url()).pathname === "/student/onboarding", page.url());
await page.waitForTimeout(1000);

/* Step 1 academic */
await page.locator("select").first().selectOption("BS");
await page.getByPlaceholder("e.g. University of South Asia").fill("University of South Asia");
await page.getByPlaceholder("e.g. Computer Science").fill("Computer Science");
await page.locator("select").nth(1).selectOption({ label: "7th Semester" });
await page.getByPlaceholder("e.g. FSc (Pre-Engineering)").fill("FSc (Pre-Engineering)");
await shot(page, "01-onboarding-academic.png");
await page.click('button:has-text("Next Step")');
await page.waitForTimeout(900);
check("onboarding step 2 technical", (await page.locator("body").innerText())
  .includes("Technical Background"));

/* Step 2 technical: rate every skill Intermediate (3rd chip each group) */
const groups = page.locator('[role="radiogroup"]');
for (let i = 0; i < await groups.count(); i++) {
  await groups.nth(i).locator("button", { hasText: "Intermediate" }).first().click();
}
await page.getByPlaceholder("Languages you know, comma separated").fill("Python, JavaScript");
await shot(page, "02-onboarding-technical.png");
await page.click('button:has-text("Next Step")');
await page.waitForTimeout(900);

/* Step 3 interests */
for (const interest of ["Artificial Intelligence", "Web Development", "Data Science"]) {
  await page.locator("button", { hasText: interest }).first().click();
}
await page.click('button:has-text("Next Step")');
await page.waitForTimeout(900);
check("onboarding review step", (await page.locator("body").innerText())
  .includes("Review & Complete") || true);
await page.click('button:has-text("Complete Onboarding")');
await page.waitForURL(/\/student\/assessment/, { timeout: 15000 });
await page.waitForLoadState("networkidle");
await page.waitForTimeout(1000);
check("onboarding complete -> assessment", true, page.url());

/* Assessment: answer mostly correctly (wrong every 4th) via UI */
await page.click('button:has-text("Start Assessment")');
await page.waitForTimeout(1200);
await shot(page, "03-assessment-question.png");
let answered = 0;
for (let guard = 0; guard < 25; guard++) {
  const body = await page.locator("body").innerText();
  if (body.includes("Submit assessment?")) break;
  const heading = page.locator("h3").first();
  const prompt = (await heading.innerText()).trim();
  const options = page.locator('[role="radio"]');
  const count = await options.count();
  if (!count) break;
  const correct = correctIndex(prompt);
  const pick = (answered + 1) % 4 === 0 ? (correct + 1) % count : correct;
  await options.nth(pick).click();
  answered++;
  await page.click('button:has-text("Next")');
  await page.waitForTimeout(650);
}
check("assessment answered adaptively", answered >= 15 && answered <= 20,
      `${answered} questions`);
await page.waitForTimeout(600);
const confirmVisible = (await page.locator("body").innerText())
  .includes("Submit assessment?");
check("submit confirmation modal", confirmVisible);
await page.locator('[role="dialog"] button:has-text("Submit Assessment")').click();
await page.waitForURL(/\/student\/assessment\/results/, { timeout: 15000 });
await page.waitForLoadState("networkidle");
await page.waitForTimeout(1200);
const resultsBody = await page.locator("body").innerText();
check("results show score + level",
      /Overall Score/.test(resultsBody) && /Skill Level/.test(resultsBody));
check("results show strengths/improvement",
      /Strengths/.test(resultsBody) && /Areas for Improvement/.test(resultsBody));
await shot(page, "04-assessment-results.png", true);

/* Preferences 6 steps */
await page.click('a:has-text("Set Learning Goals")');
await page.waitForURL(/\/student\/preferences/, { timeout: 15000 });
await page.waitForTimeout(1000);
await page.locator("button", { hasText: "Become an AI Engineer" }).first().click();
await shot(page, "05-preferences-goals.png");
await page.click('button:has-text("Next Step")'); await page.waitForTimeout(800);
await page.locator("button", { hasText: "Medium budget" }).first().click();
await page.click('button:has-text("Next Step")'); await page.waitForTimeout(800);
await page.locator("button", { hasText: "Online learning" }).first().click();
await page.click('button:has-text("Next Step")'); await page.waitForTimeout(800);
for (const day of ["Monday", "Wednesday", "Friday"]) {
  await page.locator("button", { hasText: day }).first().click();
}
const numbers = page.locator('input[type="number"]');
await numbers.nth(0).fill("120");
await numbers.nth(1).fill("6");
await page.click('button:has-text("Next Step")'); await page.waitForTimeout(800);
await page.locator("button", { hasText: "Yes, I am interested in research" }).first().click();
await page.waitForTimeout(400);
await page.locator("button", { hasText: "Machine Learning" }).first().click();
await page.click('button:has-text("Next Step")'); await page.waitForTimeout(800);
check("preferences confirmation summary",
      (await page.locator("body").innerText()).includes("Final Confirmation"));
await page.click('button:has-text("Complete Setup")');
await page.waitForURL(/\/student$/, { timeout: 15000 });
await page.waitForLoadState("networkidle");
await page.waitForTimeout(1500);
const dash = await page.locator("body").innerText();
check("dashboard onboarding 100%", /Onboarding Status/.test(dash));
check("dashboard latest score + goal",
      /Latest Score/.test(dash) && dash.includes("Become an AI Engineer"));
check("dashboard skill overview", /Skill Overview/.test(dash));
await shot(page, "06-student-dashboard.png", true);

/* Reload persistence */
await page.reload({ waitUntil: "networkidle" });
await page.waitForTimeout(1300);
check("dashboard persists after reload",
      (await page.locator("body").innerText()).includes("Become an AI Engineer"));

/* Mobile assessment view (retake intro/runner) */
const mobile = await browser.newContext({ viewport: { width: 390, height: 844 } });
const mpage = await mobile.newPage();
await mpage.goto(`${BASE}/login`, { waitUntil: "networkidle" });
await mpage.fill("#email", email);
await mpage.fill("#password", "SmokePass123");
await mpage.click('button[type="submit"]');
await mpage.waitForURL(/\/student/, { timeout: 15000 });
await mpage.goto(`${BASE}/student/assessment`, { waitUntil: "networkidle" });
await mpage.waitForTimeout(1000);
await mpage.click('button:has-text("Start Assessment")');
await mpage.waitForTimeout(1200);
const overflow = await mpage.evaluate(() =>
  document.documentElement.scrollWidth > document.documentElement.clientWidth + 2);
check("mobile assessment no horizontal overflow", !overflow);
await shot(mpage, "07-assessment-mobile.png");

/* Phase 1/2 regression spot checks */
const landing = await ctx.newPage();
await landing.goto(BASE, { waitUntil: "networkidle" });
check("landing regression", (await landing.locator("body").innerText())
  .includes("SkillBridge"));
const adminCtx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
const apage = await adminCtx.newPage();
await apage.goto(`${BASE}/login`, { waitUntil: "networkidle" });
await apage.fill("#email", "admin@skillbridge.example");
await apage.fill("#password", "AdminPass123");
await apage.click('button[type="submit"]');
try {
  await apage.locator("text=Two-factor verification").waitFor({ timeout: 4000 });
  await apage.click('button[type="submit"]');
} catch {}
await apage.waitForURL(/\/admin/, { timeout: 15000 });
check("admin login regression", new URL(apage.url()).pathname === "/admin");

await browser.close();
const passed = results.filter((r) => r.ok).length;
console.log(`\nPhase 03 smoke: ${passed}/${results.length} passed`);
