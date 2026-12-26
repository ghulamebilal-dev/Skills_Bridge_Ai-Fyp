import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, login, registerAndLogin, uniqueEmail } from "./helpers";

test("home shows the marketplace landing content and join routes", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: /skillbridge ai/i }))
    .toBeVisible();
  await expect(page.getByRole("heading", { name: /how skillbridge ai works/i }))
    .toBeVisible();
  await expect(page.getByRole("heading", { name: /for everyone, everywhere/i }))
    .toBeVisible();
  await expect(page.getByRole("link", { name: /join as/i }).first()).toBeVisible();
});

test("marketplace lists seeded verified teachers and filters", async ({ page }) => {
  await page.goto("/marketplace");
  await expect(page.getByText(/verified teacher\(s\) found/)).toBeVisible({ timeout: 15_000 });
  await page.getByLabel("Academic level").selectOption("PHD");
  await expect(page.getByText(/verified teacher\(s\) found/)).toBeVisible();
});

test("student can log in with demo account and see dashboard", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/welcome back/i).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: /personalized recommendations/i }))
    .toBeVisible({ timeout: 15_000 });
});

test("public pages render", async ({ page }) => {
  for (const [path, heading] of [
    ["/about", /about skillbridge/i], ["/how-it-works", /how it works/i],
    ["/services", /services, courses/i], ["/privacy", /privacy policy/i],
    ["/terms", /terms/i], ["/contact", /contact us/i],
  ] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: heading }).first()).toBeVisible();
  }
});

test("visitor can register as a student and reach the dashboard", async ({ page }) => {
  const email = uniqueEmail("e2e");
  await registerAndLogin(page, { name: "E2E Visitor", email });
  await expect(page.getByRole("heading", { name: /student dashboard/i })).toBeVisible({ timeout: 15_000 });
});

test("teacher and admin dashboards load for their roles", async ({ page }) => {
  await login(page, "demo.teacher1@skillbridge.example");
  await expect(page.getByRole("heading", { name: /teacher dashboard/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /earnings overview \(sandbox\)/i })).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Logout" }).first().click();
  await page.waitForURL((url) => url.pathname === "/", { timeout: 15_000 });

  await login(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await expect(page.getByRole("heading", { name: /admin dashboard/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Pending Verification").first()).toBeVisible({ timeout: 15_000 });
  await page.getByRole("link", { name: "Verification Requests" }).first().click();
  await expect(page).toHaveURL(/\/admin\/verification/, { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Verification Requests", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
});

test("marketplace compare and teacher detail booking panel", async ({ page }) => {
  await page.goto("/marketplace");
  await expect(page.getByText(/verified teacher\(s\) found/)).toBeVisible({ timeout: 15_000 });
  await page.getByLabel("Compare").first().check();
  await expect(page.getByRole("heading", { name: /comparing 1 teacher/i })).toBeVisible();
  await page.getByLabel("Minimum budget in PKR").fill("1000");
  await expect(page.getByText(/verified teacher\(s\) found/)).toBeVisible();
  await page.getByRole("link", { name: /view profile/i }).first().click();
  await expect(page.getByRole("heading", { name: /services & courses/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/free trial/i).first()).toBeVisible();
});

test("contact form submits and main pages have no console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => { if (msg.type() === "error") errors.push(msg.text()); });
  await page.goto("/contact");
  await page.getByLabel("Name").fill("E2E Visitor");
  await page.getByLabel("Email").fill("visitor@test.example");
  await page.getByLabel("Subject").fill("E2E question");
  await page.getByLabel("Message").fill("Hello, this is an end-to-end test message.");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText(/received|thank/i).first()).toBeVisible({ timeout: 15_000 });
  await page.goto("/");
  await page.goto("/marketplace");
  await expect(page.getByText(/verified teacher\(s\) found/)).toBeVisible({ timeout: 15_000 });
  expect(errors).toEqual([]);
});
