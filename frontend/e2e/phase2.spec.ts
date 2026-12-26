import { expect, test } from "@playwright/test";
import { login, registerAndLogin, uniqueEmail } from "./helpers";

test("courses catalogue, enrollment and lesson progress", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await page.goto("/courses");
  await expect(page.getByRole("heading", { name: /course catalogue/i })).toBeVisible();
  await page.getByRole("link", { name: /matric mathematics crash course/i }).first().click();
  await expect(page.getByRole("heading", { name: /course content/i }))
    .toBeVisible({ timeout: 15_000 });
  const enroll = page.getByRole("button", { name: "Enroll now" });
  if (await enroll.isVisible().catch(() => false)) {
    await enroll.click();
    await expect(page.getByText(/enrolled|pending payment/i).first()).toBeVisible({ timeout: 15_000 });
  }
  const pay = page.getByRole("button", { name: /complete sandbox payment/i });
  if (await pay.isVisible().catch(() => false)) {
    await pay.click();
    await expect(page.getByText(/course unlocked/i)).toBeVisible({ timeout: 15_000 });
  }
  const complete = page.getByRole("button", { name: "Mark complete" }).first();
  if (await complete.isVisible().catch(() => false)) {
    await complete.click();
    await expect(page.getByText(/your progress/i)).toBeVisible({ timeout: 15_000 });
  }
});

test("assessment attempt and scoring", async ({ page }) => {
  const email = uniqueEmail("e2e-assess");
  await registerAndLogin(page, { name: "Assessment Student", email });
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  // Set BS level so the seeded BS assessment is eligible (level gate is strict).
  await page.goto("/student/profile");
  await expect(page.getByRole("heading", { name: "My Profile", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
  await page.getByLabel("Academic level").selectOption("BS");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved. Your changes are live.")).toBeVisible({
    timeout: 15_000,
  });

  await page.goto("/assessments");
  await expect(page.getByRole("heading", { name: /^assessments$/i, level: 1 })).toBeVisible({
    timeout: 15_000,
  });
  const startLink = page.getByRole("link", { name: "Start assessment" }).first();
  await expect(startLink).toBeVisible({ timeout: 15_000 });
  await startLink.click();
  await page.getByRole("button", { name: "Start attempt" }).click();
  await expect(page.getByText(/time remaining/i)).toBeVisible({ timeout: 15_000 });
  const radios = page.locator('input[type="radio"]');
  const count = await radios.count();
  expect(count).toBeGreaterThan(0);
  // Answer first option of each question group.
  const names = new Set<string>();
  for (let i = 0; i < count; i++) {
    const name = await radios.nth(i).getAttribute("name");
    if (name && !names.has(name)) {
      names.add(name);
      await radios.nth(i).check();
    }
  }
  await page.getByRole("button", { name: /submit answers/i }).click();
  await expect(page.getByText(/you scored/i)).toBeVisible({ timeout: 15_000 });
});

test("gamification, research and wellbeing pages", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await page.goto("/gamification");
  await expect(page.getByRole("heading", { name: /achievements/i }).first()).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText(/XP/).first()).toBeVisible({ timeout: 15_000 });
  await page.goto("/research");
  await expect(page.getByRole("heading", { name: /research mentorship/i }).first())
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/astrophysics/i).first()).toBeVisible({ timeout: 15_000 });
  await page.goto("/wellbeing");
  await expect(page.getByRole("heading", { name: /student wellbeing/i }).first())
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/voluntary wellbeing screening/i)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/not a diagnosis/i).first()).toBeVisible();
});

test("psychologist dashboard loads with upcoming sessions and appointments", async ({ page }) => {
  await login(page, "demo.psychologist@skillbridge.example");
  await expect(page.getByRole("heading", { name: /psychologist dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /upcoming sessions/i }))
    .toBeVisible({ timeout: 15_000 });
  await page.goto("/psychologist/appointments");
  await expect(page.getByRole("heading", { name: "Appointments", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
});

test("teacher dashboard shows Phase 2 overview", async ({ page }) => {
  await login(page, "demo.teacher1@skillbridge.example");
  await expect(page.getByRole("heading", { name: /teacher dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /earnings overview \(sandbox\)/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/sandbox earnings/i).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: /teaching tools/i })).toBeVisible();
});

test("classroom page lists sessions honestly", async ({ page }) => {
  await login(page, "demo.teacher1@skillbridge.example");
  await expect(page.getByRole("heading", { name: /teacher dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await page.goto("/classroom");
  await expect(page.getByRole("heading", { name: /virtual classroom/i }).first())
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/peer-to-peer webrtc/i).first()).toBeVisible({ timeout: 15_000 });
});
