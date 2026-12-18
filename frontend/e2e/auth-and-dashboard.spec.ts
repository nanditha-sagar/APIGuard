import { expect, test } from "@playwright/test";
import { createUniqueUser, registerAndLoginViaUI } from "./fixtures";

test.describe("Auth, Protected Routes, and Dashboard", () => {
  test("redirects unauthenticated users and validates signup/login errors", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login$/);

    await page.goto("/analytics");
    await expect(page).toHaveURL(/\/login$/);

    // Signup validation error (weak password)
    await page.goto("/signup");
    await page.getByLabel("Full Name").fill("Test User");
    await page.getByLabel("Email").fill("bad@example.com");
    await page.getByLabel("Password", { exact: true }).fill("weak");
    await page.getByLabel("Confirm Password").fill("weak");
    await page.getByRole("button", { name: "Sign Up" }).click();
    await expect(page.getByText(/at least 8 characters/i)).toBeVisible();

    // Login error (invalid credentials)
    await page.goto("/login");
    await page.getByLabel("Email").fill("nobody@example.com");
    await page.getByLabel("Password", { exact: true }).fill("WrongPassword123!");
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page.getByText(/Invalid email or password/i)).toBeVisible();
  });

  test("registers, logs in, persists session across reload, shows empty dashboard, and logs out", async ({
    page,
  }) => {
    const user = createUniqueUser("auth");
    await registerAndLoginViaUI(page, user);

    // Empty dashboard state for new user
    await expect(page.getByText("0.00%")).toBeVisible();
    await expect(page.getByText("Cold Start (Rule-Based)")).toBeVisible();
    await expect(page.getByText("No anomalies recorded yet.")).toBeVisible();

    // Page refresh preserves authenticated session
    await page.reload();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText(`Welcome back, ${user.fullName}!`)).toBeVisible();

    // Logout clears session and protects routes again
    await page.getByRole("button", { name: /Logout/i }).click();
    await expect(page).toHaveURL(/\/login$/);
    await page.goto("/logs");
    await expect(page).toHaveURL(/\/login$/);
  });
});
