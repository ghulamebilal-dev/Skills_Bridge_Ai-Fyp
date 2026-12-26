import { expect, test } from "@playwright/test";
import { ADMIN_EMAIL, ADMIN_PASSWORD, login } from "./helpers";

test("assistant shows honest provider status and answers via fallback", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/assistant");
  await expect(page).toHaveURL(/\/student\/assistant/);
  await expect(page.getByRole("heading", { name: "AI Assistant", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
  // No LLM credentials in this environment: status must say so honestly.
  await expect(page.getByText(/no AI model configured|AI provider not configured/i).first())
    .toBeVisible({ timeout: 15_000 });

  await page.getByLabel("Type your question").fill("How is my progress?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  const answer = page.getByRole("article", { name: "Assistant answer" }).first();
  await expect(answer).toBeVisible({ timeout: 25_000 });
  // Fallback answers are labelled as such, never as LLM output.
  await expect(answer.getByText(/Course-grounded mode — AI provider not configured/i))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("button", { name: "This answer was helpful" }).first())
    .toBeVisible();
});

test("assistant suggested prompt returns a grounded answer", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/student/assistant");
  await expect(page.getByRole("heading", { name: "AI Assistant", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
  const prompt = page.getByRole("button", {
    name: "What should I study next based on my progress?",
  });
  await expect(prompt).toBeVisible({ timeout: 15_000 });
  await prompt.click();
  await expect(page.getByRole("article", { name: "Assistant answer" }).first())
    .toBeVisible({ timeout: 25_000 });
});

test("student dashboard shows personalized recommendations and match scores", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /personalized recommendations/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/student/recommendations/teachers");
  await expect(page.getByRole("heading", { name: "Recommended Teachers", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
  // Either matched teachers (each with a transparent match score) or the
  // honest empty state — never invented matches.
  await expect(page.getByText(/% match|No teachers match/i).first())
    .toBeVisible({ timeout: 15_000 });
});

test("adaptive assessment page loads and starts a session", async ({ page }) => {
  await login(page, "demo.student@skillbridge.example");
  await expect(page.getByRole("heading", { name: /student dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/adaptive");
  await expect(page.getByRole("heading", { name: /adaptive assessment/i }).first())
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/baseline item parameters, not calibrated/i).first())
    .toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: /start adaptive session/i }).click();
  await expect(page.getByText(/ability estimate theta/i))
    .toBeVisible({ timeout: 15_000 });
});

test("teacher AI assistant page manages course knowledge and policies", async ({ page }) => {
  await login(page, "demo.teacher1@skillbridge.example");
  await expect(page.getByRole("heading", { name: /teacher dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/expert/ai-assistant");
  await expect(page.getByRole("heading", { name: "AI Assistant", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /AI Knowledge Documents/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /Course AI Instructions/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /Assignment AI Policies/i }))
    .toBeVisible({ timeout: 15_000 });
});

test("admin AI section loads with registry and dataset warnings", async ({ page }) => {
  await login(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await expect(page.getByRole("heading", { name: /admin dashboard/i }))
    .toBeVisible({ timeout: 15_000 });

  await page.goto("/admin/ai");
  await expect(page.getByRole("heading", { name: "AI Console", level: 1 }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /AI platform/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/AI Provider (Not )?Configured/i).first())
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /Model registry/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /Execution log/i }))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/only smoke-tests the pipeline/i))
    .toBeVisible({ timeout: 15_000 });
});
