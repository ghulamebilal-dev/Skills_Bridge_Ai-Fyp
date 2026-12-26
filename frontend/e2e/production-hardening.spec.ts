import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, login, registerAndLogin, uniqueEmail } from "./helpers";

const API_URL = process.env.E2E_API_URL ?? "http://localhost:8100/api/v1";

test("researcher registers, verifies, and manages profile publications", async ({ page }) => {
  const email = uniqueEmail("e2e-researcher");
  await registerAndLogin(page, { name: "Dr. E2E Researcher", email, role: "RESEARCHER" });
  await expect(page.getByRole("heading", { name: /researcher \/ mentor dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.getByRole("link", { name: "Publications" }).first().click();
  await expect(page).toHaveURL(/\/researcher\/publications/);
  await expect(page.getByRole("heading", { name: "Publications", level: 1 })).toBeVisible();

  await page.getByLabel("Title").fill("E2E Publication on AI Tutoring");
  await page.getByLabel("Authors").fill("Dr. E2E Researcher");
  await page.getByLabel("Venue / journal").fill("Journal of E2E Testing");
  await page.getByLabel("Year").fill("2026");
  await page.getByLabel(/URL/).fill("https://example.org/e2e-paper");
  await page.getByRole("button", { name: "Add publication" }).click();
  await expect(page.getByText("Publication added to your profile.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("E2E Publication on AI Tutoring").first()).toBeVisible();

  // Edit the record through the UI.
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("Title").fill("E2E Publication on AI Tutoring (Revised)");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Publication updated.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("E2E Publication on AI Tutoring (Revised)").first()).toBeVisible();

  // Remove it and confirm the empty state returns.
  await page.getByRole("button", { name: "Remove" }).click();
  await expect(page.getByText("Publication removed.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/no publications yet/i)).toBeVisible();
});

test("student settings lists the current session and signs out all devices", async ({ page, request }) => {
  const email = uniqueEmail("e2e-sessions");
  await registerAndLogin(page, { name: "Session Student", email });
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/student/settings");
  await expect(page.getByRole("heading", { name: "Active sessions" })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("This device").first()).toBeVisible({ timeout: 15_000 });

  const refreshToken = await page.evaluate(() =>
    localStorage.getItem("skillbridge_refresh_token") ??
      sessionStorage.getItem("skillbridge_refresh_token"),
  );
  expect(refreshToken).toBeTruthy();

  await page.getByRole("button", { name: "Sign out all devices" }).click();
  await expect(page).toHaveURL(/\/login\?signedOut=/, { timeout: 15_000 });

  // The old refresh token really is revoked server-side (not just cleared locally).
  const replay = await request.post(`${API_URL}/auth/refresh`, {
    data: { refresh_token: refreshToken },
  });
  expect(replay.status()).toBe(401);

  // The revoked session cannot silently restore the protected page.
  await page.goto("/student/settings");
  await expect(page).toHaveURL(/\/login/, { timeout: 15_000 });
});

test("teacher and psychologist register unique accounts and pass email OTP 2FA", async ({ page }) => {
  const teacherEmail = uniqueEmail("e2e-teacher");
  await registerAndLogin(page, { name: "E2E Teacher", email: teacherEmail, role: "TEACHER" });
  await expect(page.getByRole("heading", { name: /teacher dashboard/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /earnings overview \(sandbox\)/i })).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Logout" }).first().click();
  await page.waitForURL((url) => url.pathname === "/", { timeout: 15_000 });

  const psychEmail = uniqueEmail("e2e-psych");
  await registerAndLogin(page, { name: "E2E Psychologist", email: psychEmail, role: "PSYCHOLOGIST" });
  await expect(page.getByRole("heading", { name: /psychologist dashboard/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /upcoming sessions/i })).toBeVisible({ timeout: 15_000 });
});

test("admin monitors payments, email deliveries and webhook events", async ({ page }) => {
  // Register a fresh account so this test never depends on test ordering for
  // the transactional email ledger rows.
  const email = uniqueEmail("e2e-ledger");
  await registerAndLogin(page, { name: "Ledger Student", email });
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Logout" }).first().click();
  await page.waitForURL((url) => url.pathname === "/", { timeout: 15_000 });

  await login(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await expect(page.getByRole("heading", { name: /admin dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/admin/payments");
  await expect(page.getByRole("heading", { name: "Payments & Refunds", level: 1 })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Settled gross").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Transactions" })).toBeVisible({ timeout: 15_000 });

  await page.goto("/admin/emails");
  await expect(page.getByRole("heading", { name: "Email Deliveries", level: 1 })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Delivery ledger" })).toBeVisible({ timeout: 15_000 });
  // Earlier registrations in this flow record honest failed rows while SMTP
  // is unconfigured locally — never a fake "sent" status.
  await expect(page.getByText("verify_email").first()).toBeVisible({ timeout: 15_000 });

  await page.goto("/admin/webhooks");
  await expect(page.getByRole("heading", { name: "Webhook Events", level: 1 })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Event ledger" })).toBeVisible({ timeout: 15_000 });
});
