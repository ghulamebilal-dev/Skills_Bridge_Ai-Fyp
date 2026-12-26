import { expect, test, type Page } from "@playwright/test";
import { registerAndLogin, uniqueEmail } from "./helpers";

// Added by the Phase 1+2 end-to-end audit: screening UI flow, every route
// responding, mobile viewport, and console-error sweep.

async function registerStudent(page: Page) {
  const email = uniqueEmail("e2e-audit");
  await registerAndLogin(page, { name: "Audit Student", email });
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  return email;
}

test("wellbeing screening flow with consent and safety wording", async ({ page }) => {
  await registerStudent(page);
  await page.goto("/wellbeing");
  await expect(page.getByRole("heading", { name: /student wellbeing/i })).toBeVisible();
  await expect(page.getByText(/voluntary wellbeing screening/i))
    .toBeVisible({ timeout: 15_000 });
  // Answer every PHQ-9 question with the first option ("Not at all").
  const radios = page.locator('input[type="radio"]');
  const count = await radios.count();
  expect(count).toBeGreaterThanOrEqual(36); // 9 questions x 4 options
  const names = new Set<string>();
  for (let i = 0; i < count; i++) {
    const name = await radios.nth(i).getAttribute("name");
    if (name && !names.has(name)) {
      names.add(name);
      await radios.nth(i).check();
    }
  }
  const submit = page.getByRole("button", { name: /submit screening/i });
  await expect(submit).toBeDisabled(); // consent not yet given
  await page.getByLabel(/I agree to take part and understand how my data is used/i).check();
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(page.getByText(/PHQ9 score:/i)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/not a diagnosis/i).first())
    .toBeVisible({ timeout: 15_000 });
});

test("all public routes respond 200", async ({ page }) => {
  const routes = ["/", "/about", "/how-it-works", "/marketplace", "/services",
    "/courses", "/assessments", "/research", "/wellbeing", "/gamification",
    "/classroom", "/notifications", "/contact", "/login", "/register",
    "/forgot-password", "/privacy", "/terms"];
  for (const route of routes) {
    // domcontentloaded + one retry: auth-gated pages client-redirect, which
    // can abort a "load" navigation in Firefox (NS_BINDING_ABORTED).
    let response = await page.goto(route, { waitUntil: "domcontentloaded" })
      .catch(() => null);
    if (!response) {
      response = await page.goto(route, { waitUntil: "domcontentloaded" });
    }
    expect(response?.status(), route).toBe(200);
  }
});

test("mobile viewport marketplace and dashboard", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/marketplace");
  await expect(page.getByRole("heading", { name: /find|teacher/i }).first())
    .toBeVisible({ timeout: 15_000 });
  await registerStudent(page);
  await page.goto("/courses");
  await expect(page.getByRole("heading", { name: /course catalogue/i }))
    .toBeVisible({ timeout: 15_000 });
});

test("no console errors across main pages", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(String(err)));
  await registerStudent(page);
  for (const route of ["/", "/marketplace", "/courses", "/assessments",
    "/gamification", "/research", "/wellbeing", "/classroom",
    "/notifications", "/student"]) {
    await page.goto(route);
    await page.waitForTimeout(800);
  }
  const real = errors.filter((e) => !/favicon/i.test(e));
  expect(real).toEqual([]);
});
