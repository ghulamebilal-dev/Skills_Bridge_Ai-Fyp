import { expect, type Page } from "@playwright/test";

export const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL ?? "admin@skillbridge.example";
export const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "AdminPass123";

/**
 * Sign in through the real login page. Privileged roles (teacher, researcher,
 * psychologist, admin) receive an email OTP step; in local development the
 * server exposes the code (EXPOSE_DEV_TOKENS=true) and the login page
 * pre-fills it, so the helper submits it. In production the code must come
 * from the real mailbox instead.
 */
export async function login(page: Page, email: string, password = "DemoPass123") {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Login", exact: true }).click();

  const verify = page.getByRole("button", { name: /verify (&|and) login/i });
  const leftLogin = page
    .waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 20_000 })
    .catch(() => {});
  await Promise.race([
    verify.waitFor({ state: "visible", timeout: 20_000 }).catch(() => {}),
    leftLogin,
  ]);
  if (await verify.isVisible().catch(() => false)) {
    const code = page.locator("#code");
    await expect(code).not.toHaveValue("", { timeout: 10_000 });
    await verify.click();
    await page.waitForURL((url) => !url.pathname.startsWith("/login"), {
      timeout: 20_000,
    });
  }

  // Tokens are persisted before the post-login navigation settles.
  await page.waitForFunction(
    () =>
      Boolean(
        localStorage.getItem("skillbridge_access_token") ||
          sessionStorage.getItem("skillbridge_access_token"),
      ),
    undefined,
    { timeout: 20_000 },
  );
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), {
    timeout: 20_000,
  });
}

export function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@test.example`;
}

/**
 * Register a unique account through the UI, verify the email address using
 * the development token prefilled on /verify-email (no SMTP locally), then
 * sign in separately as the app requires. New students are routed to
 * onboarding on first login because they have no academic level yet; the
 * helper lands them on their dashboard, which is directly reachable and is
 * what the workflow specs assert against.
 */
export async function registerAndLogin(
  page: Page,
  opts: {
    name: string;
    email: string;
    password?: string;
    role?: "STUDENT" | "TEACHER" | "RESEARCHER" | "PSYCHOLOGIST";
  },
) {
  const password = opts.password ?? "Pass1234";
  const role = opts.role ?? "STUDENT";
  await page.goto(`/register?role=${role}`);
  await page.getByLabel("Full name").fill(opts.name);
  await page.getByLabel("Email").fill(opts.email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create Account" }).click();
  await expect(page).toHaveURL(/\/verify-email/, { timeout: 20_000 });
  await expect(page.locator("#token")).not.toHaveValue("", { timeout: 10_000 });
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(page.getByRole("heading", { name: /email verified/i })).toBeVisible({
    timeout: 20_000,
  });
  await login(page, opts.email, password);
  if (page.url().includes("/student/onboarding")) {
    await page.goto("/student");
  }
}
