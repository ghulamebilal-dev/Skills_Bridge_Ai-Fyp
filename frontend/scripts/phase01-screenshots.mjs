/**
 * Phase 01 smoke test + screenshots (Playwright, Firefox or Chromium).
 * Prerequisites: backend on :8000 (seeded, EXPOSE_DEV_TOKENS=true) and
 * frontend production server on :3000. See README "Screenshots & smoke test".
 * Usage: node frontend/scripts/phase01-screenshots.mjs
 */
import { firefox, chromium } from "playwright-core";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://127.0.0.1:3000";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "docs", "screenshots");
await mkdir(OUT, { recursive: true });

let browser;
try { browser = await firefox.launch(); }
catch { browser = await chromium.launch(); }

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
  if (!ok) process.exitCode = 1;
};
const shot = async (page, name, fullPage = false) => {
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(OUT, name), fullPage });
  console.log(`shot  ${name}`);
};

async function login(page, email, password) {
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  await page.fill("#email", email);
  await page.fill("#password", password);
  await page.click('button[type="submit"]');
  // Privileged roles get an inline 2FA step (dev code pre-filled locally).
  const twoFactor = page.locator("text=Two-factor verification");
  try {
    await twoFactor.waitFor({ timeout: 4000 });
    await page.click('button[type="submit"]');
  } catch { /* student: no 2FA */ }
  await page.waitForURL(/\/(student|expert|researcher|psychologist|admin)/, { timeout: 15000 });
  await page.waitForLoadState("networkidle");
  return new URL(page.url()).pathname;
}

// ---------- Landing (desktop + mobile) ----------
{
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  const page = await ctx.newPage();
  await page.goto(BASE, { waitUntil: "networkidle" });
  check("landing hero heading", await page.locator("h1").first().innerText().then(t => t.includes("SkillBridge")));
  check("landing feature bar", await page.locator("#features").innerText().then(t => t.includes("Gamified")));
  check("landing how-it-works", await page.locator("#how-it-works").innerText().then(t => t.includes("Achieve More")));
  check("landing roles", await page.locator("#our-roles").innerText().then(t => t.includes("Researchers / Mentors")));
  check("landing footer 2027", await page.locator("footer").innerText().then(t => t.includes("© 2027 SkillBridge AI")));
  await shot(page, "01-landing-desktop.png");
  await shot(page, "01-landing-desktop-full.png", true);
  // Nav anchors
  for (const [label, hash] of [["Features", "#features"], ["How It Works", "#how-it-works"],
                               ["Our Roles", "#our-roles"], ["About", "#about"]]) {
    await page.click(`header nav a:has-text("${label}")`);
    await page.waitForTimeout(600);
    check(`nav anchor ${label}`, page.url().includes(hash), page.url());
  }
  await page.goto(BASE, { waitUntil: "networkidle" });
  // Role card -> role selection preselected
  await page.click('#our-roles a[href="/join?role=RESEARCHER"]');
  await page.waitForURL(/\/join/);
  const checked = await page.locator('[role="radio"][aria-checked="true"]').innerText();
  check("role card preselects researcher", checked.includes("Researcher"), checked.split("\n")[0]);
  await shot(page, "02-role-selection.png", true);
  await ctx.close();

  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const mpage = await mobile.newPage();
  await mpage.goto(BASE, { waitUntil: "networkidle" });
  await shot(mpage, "01-landing-mobile.png");
  await shot(mpage, "01-landing-mobile-full.png", true);
  await mobile.close();
}

// ---------- Register -> verify -> student dashboard (fresh user) ----------
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const page = await ctx.newPage();
  const email = `phase01-${Date.now()}@example.com`;
  await page.goto(`${BASE}/join`, { waitUntil: "networkidle" });
  await page.click('[role="radio"]:has-text("Student")');
  await page.click('button:has-text("Continue as Student")');
  await page.waitForURL(/\/register/);
  await page.fill("#full-name", "Phase One Student");
  await page.fill("#email", email);
  await page.fill("#password", "LearnPass123");
  await shot(page, "03-register.png");
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/verify-email/, { timeout: 15000 });
  check("register lands on verify-email", true, page.url().split("?")[0]);
  await page.waitForLoadState("networkidle");
  await shot(page, "04-email-verification.png");
  await page.click('button:has-text("Verify email")');
  await page.waitForSelector("text=Email verified", { timeout: 10000 });
  check("email verification succeeds", true);
  await page.click('button:has-text("Go to my dashboard")');
  await page.waitForURL(/\/student/, { timeout: 15000 });
  await page.waitForLoadState("networkidle");
  check("verified student reaches dashboard", true, new URL(page.url()).pathname);
  // Wrong role: student opening /admin is redirected to own dashboard
  await page.goto(`${BASE}/admin`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1200);
  check("wrong role redirected to own dashboard", new URL(page.url()).pathname === "/student",
    new URL(page.url()).pathname);
  await ctx.close();
}

// ---------- Unauthenticated protected route ----------
{
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/student`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1200);
  check("unauthenticated /student -> /login", new URL(page.url()).pathname === "/login",
    new URL(page.url()).pathname);
  await shot(page, "05-login.png");
  await ctx.close();
}

// ---------- Demo dashboards per role ----------
const DEMO = [
  ["demo.student@skillbridge.example", "DemoPass123", "/student", "06-student-dashboard.png"],
  ["demo.teacher1@skillbridge.example", "DemoPass123", "/expert", "07-teacher-dashboard.png"],
  ["demo.researcher@skillbridge.example", "DemoPass123", "/researcher", "08-researcher-dashboard.png"],
  ["demo.psychologist@skillbridge.example", "DemoPass123", "/psychologist", "09-psychologist-dashboard.png"],
  ["admin@skillbridge.example", "AdminPass123", "/admin", "10-admin-dashboard.png"],
];
for (const [email, password, expected, file] of DEMO) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const page = await ctx.newPage();
  const landed = await login(page, email, password);
  check(`login ${email} -> ${expected}`, landed === expected, landed);
  await shot(page, file, true);
  if (expected === "/admin") {
    await page.goto(`${BASE}/admin/verification`, { waitUntil: "networkidle" });
    await shot(page, "10-admin-verification.png", true);
    const pending = await page.locator("text=Demo Pending").count();
    check("admin queue shows pending demo profiles", pending > 0, `${pending} pending rows`);
    if (pending > 0) {
      const row = page.locator("li", { hasText: "Demo Pending Psychologist" }).first();
      if (await row.count()) {
        await row.locator('button:has-text("Approve")').click();
        await page.waitForSelector("text=Profile approved and verified", { timeout: 10000 });
        check("admin approves pending psychologist", true);
      }
    }
    await page.goto(`${BASE}/admin/users`, { waitUntil: "networkidle" });
    check("admin users page", (await page.locator("body").innerText()).includes("User Management"));
    await page.goto(`${BASE}/admin/content`, { waitUntil: "networkidle" });
    check("admin content page", (await page.locator("body").innerText()).includes("Content Management"));
    await page.goto(`${BASE}/admin/audit-logs`, { waitUntil: "networkidle" });
    check("admin audit logs page", (await page.locator("body").innerText()).includes("Audit Logs"));
    await page.goto(`${BASE}/admin/settings`, { waitUntil: "networkidle" });
    check("admin settings page", (await page.locator("body").innerText()).includes("System Settings"));
  }
  await ctx.close();
}

// ---------- Password recovery (dev token flow) ----------
{
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/forgot-password`, { waitUntil: "networkidle" });
  await page.fill("#email", "demo.student@skillbridge.example");
  await page.click('button[type="submit"]');
  await page.waitForSelector("text=Development mode", { timeout: 10000 });
  check("forgot-password surfaces dev token honestly", true);
  await shot(page, "05-forgot-password.png");
  await ctx.close();
}

await browser.close();
const failed = results.filter(r => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} smoke checks passed`);
if (failed.length) process.exit(1);
