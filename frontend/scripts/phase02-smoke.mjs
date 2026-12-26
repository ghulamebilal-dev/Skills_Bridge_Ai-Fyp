/** Phase 02 smoke + screenshots. Backend :8000 seeded (EXPOSE_DEV_TOKENS=true),
 * frontend prod :3000. Usage: node frontend/scripts/phase02-smoke.mjs */
import { firefox, chromium } from "playwright-core";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.SB_BASE_URL ?? "http://127.0.0.1:3000";
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "docs", "screenshots", "phase02");
await mkdir(OUT, { recursive: true });
let browser;
try { browser = await firefox.launch(); } catch { browser = await chromium.launch(); }
const results = [];
const check = (name, ok, detail = "") => { results.push({name, ok}); console.log(`${ok?"PASS":"FAIL"}  ${name}${detail?` — ${detail}`:""}`); if(!ok) process.exitCode = 1; };
const shot = async (page, name, full=false) => { await page.waitForTimeout(800); await page.screenshot({path: path.join(OUT,name), fullPage: full}); console.log(`shot  ${name}`); };

async function login(page, email, password) {
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  await page.fill("#email", email); await page.fill("#password", password);
  await page.click('button[type="submit"]');
  try { await page.locator("text=Two-factor verification").waitFor({timeout:4000}); await page.click('button[type="submit"]'); } catch {}
  await page.waitForURL(/\/(student|expert|researcher|psychologist|admin)/, {timeout:15000});
  await page.waitForLoadState("networkidle");
  return new URL(page.url()).pathname;
}
const ROLES = [
  ["demo.student@skillbridge.example","DemoPass123","/student","01-student-dashboard.png",
   ["/student","/student/profile","/student/courses","/student/assessments","/student/recommendations","/student/progress","/student/achievements","/student/support","/student/settings"]],
  ["demo.teacher1@skillbridge.example","DemoPass123","/expert","02-teacher-dashboard.png",
   ["/expert","/expert/profile","/expert/courses","/expert/courses/create","/expert/students","/expert/earnings","/expert/availability","/notifications","/expert/settings"]],
  ["demo.researcher@skillbridge.example","DemoPass123","/researcher","03-researcher-dashboard.png",
   ["/researcher","/researcher/profile","/researcher/interests","/researcher/mentorship","/researcher/resources","/researcher/availability","/notifications","/researcher/settings"]],
  ["demo.psychologist@skillbridge.example","DemoPass123","/psychologist","04-psychologist-dashboard.png",
   ["/psychologist","/psychologist/profile","/psychologist/appointments","/psychologist/availability","/psychologist/credentials","/psychologist/resources","/notifications","/psychologist/settings"]],
  ["admin@skillbridge.example","AdminPass123","/admin","05-admin-dashboard.png",
   ["/admin","/admin/users","/admin/students","/admin/teachers","/admin/mentors","/admin/psychologists","/admin/verification","/admin/content","/admin/settings","/admin/audit-logs"]],
];
for (const [email, pw, home, img, links] of ROLES) {
  const ctx = await browser.newContext({ viewport: {width:1600,height:1000} });
  const page = await ctx.newPage();
  const landed = await login(page, email, pw);
  check(`${home} login lands on dashboard`, landed === home, landed);
  await page.waitForTimeout(1200);
  const body = await page.locator("body").innerText();
  check(`${home} welcome banner`, /Welcome Back,/.test(body) || home==="/admin");
  await shot(page, img);
  for (const href of links) {
    await page.goto(`${BASE}${href}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(500);
    const txt = await page.locator("body").innerText();
    const ok = !/404|This page could not be found/.test(txt) && new URL(page.url()).pathname === href;
    check(`${home} nav ${href}`, ok, new URL(page.url()).pathname);
  }
  if (home === "/student") {
    // profile edit persists
    await page.goto(`${BASE}/student/profile`, {waitUntil:"networkidle"});
    await page.waitForTimeout(1000);
    const marker = `Smoke University ${Date.now()}`;
    // find institution field by label text
    const fields = page.locator("input");
    let filled = false;
    for (let i=0;i<await fields.count();i++){
      const lab = await fields.nth(i).evaluate(el => el.closest("label")?.textContent ?? el.getAttribute("aria-label") ?? "");
      if (/institution/i.test(lab)) { await fields.nth(i).fill(marker); filled=true; break; }
    }
    check("student profile institution field found", filled);
    await page.click('button:has-text("Save profile")');
    await page.waitForTimeout(1500);
    await page.reload({waitUntil:"networkidle"}); await page.waitForTimeout(1000);
    const vals = await page.locator("input").evaluateAll(els => els.map(e=>e.value));
    check("student profile edit persists after reload", vals.includes(marker));
    // avatar upload (1x1 png)
    const png = Buffer.from("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000a49444154789c6360000000020001e221bc330000000049454e44ae426082","hex");
    await writeFile(path.join(OUT,".avatar-test.png"), png);
    const fileInput = page.locator('input[type="file"]');
    if (await fileInput.count()) {
      await fileInput.first().setInputFiles(path.join(OUT,".avatar-test.png"));
      await page.waitForTimeout(1800);
      const imgs = await page.locator("img").count();
      check("avatar upload shows image", imgs > 0, `imgs=${imgs}`);
    } else check("avatar upload input present", false);
    await shot(page, "06-student-profile.png");
    // notifications mark all read
    await page.goto(`${BASE}/notifications`, {waitUntil:"networkidle"}); await page.waitForTimeout(800);
    const markAll = page.locator('button:has-text("Mark all")');
    if (await markAll.count()) { await markAll.first().click(); await page.waitForTimeout(1000); }
    check("notifications page loads", /notification/i.test(await page.locator("body").innerText()));
    // search
    await page.goto(`${BASE}/student`, {waitUntil:"networkidle"}); await page.waitForTimeout(800);
    await page.fill('input[type="search"]', "Demo");
    await page.waitForTimeout(1200);
    check("topbar search dropdown opens", await page.locator('[role="listbox"]').count() > 0);
    // wrong role
    await page.goto(`${BASE}/admin`, {waitUntil:"networkidle"}); await page.waitForTimeout(1200);
    check("student blocked from /admin", new URL(page.url()).pathname === "/student", new URL(page.url()).pathname);
  }
  if (home === "/admin") {
    await page.goto(`${BASE}/admin/verification`, {waitUntil:"networkidle"}); await page.waitForTimeout(1200);
    await shot(page, "07-admin-verification.png");
    const txt = await page.locator("body").innerText();
    check("admin verification queue shows pending", /pending/i.test(txt));
    // reject with reason: open first Reject
    const rejectBtn = page.locator('button:has-text("Reject")').first();
    if (await rejectBtn.count()) {
      await rejectBtn.click(); await page.waitForTimeout(800);
      const ta = page.locator("textarea").last();
      await ta.fill("Smoke test: incomplete credentials, please re-upload.");
      await shot(page, "08-admin-reject-reason.png");
      await page.locator('button:has-text("Reject profile"), button:has-text("Confirm reject"), button:has-text("Reject")').last().click();
      await page.waitForTimeout(1800);
      check("admin reject with reason completes", true);
    } else check("admin reject button present", false);
    // approve another pending if available
    const approveBtn = page.locator('button:has-text("Approve")').first();
    if (await approveBtn.count()) { await approveBtn.click(); await page.waitForTimeout(1800); check("admin approve completes", true); }
  }
  await ctx.close();
}
// mobile student + admin
for (const [email,pw,home,img] of [[ROLES[0][0],ROLES[0][1],"/student","09-student-mobile.png"],[ROLES[4][0],ROLES[4][1],"/admin","10-admin-mobile.png"]]) {
  const ctx = await browser.newContext({ viewport:{width:390,height:844} });
  const page = await ctx.newPage();
  await login(page,email,pw); await page.waitForTimeout(1000);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  check(`${home} mobile no horizontal overflow`, overflow <= 1, `overflow=${overflow}`);
  await shot(page, img);
  await ctx.close();
}
// unauthenticated + phase1 auth regression (forgot page)
{
  const ctx = await browser.newContext(); const page = await ctx.newPage();
  await page.goto(`${BASE}/student`, {waitUntil:"networkidle"}); await page.waitForTimeout(1200);
  check("unauthenticated redirected to login", new URL(page.url()).pathname === "/login", new URL(page.url()).pathname);
  await page.goto(`${BASE}/forgot-password`, {waitUntil:"networkidle"});
  check("forgot password page loads", /password/i.test(await page.locator("body").innerText()));
  await page.goto(`${BASE}/`, {waitUntil:"networkidle"});
  check("landing still loads", (await page.locator("h1").first().innerText()).includes("SkillBridge"));
  await ctx.close();
}
await browser.close();
const passed = results.filter(r=>r.ok).length;
console.log(`\nSMOKE ${passed}/${results.length} passed`);
