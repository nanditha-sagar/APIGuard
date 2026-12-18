import { expect, type Page } from "@playwright/test";

export const BACKEND_URL = "http://127.0.0.1:8001";

export interface TestUser {
  fullName: string;
  email: string;
  password: string;
}

export function createUniqueUser(prefix: string): TestUser {
  const suffix = `${Date.now()}_${Math.floor(Math.random() * 10000)}`;
  return {
    fullName: `E2E ${prefix}`,
    email: `e2e_${prefix}_${suffix}@example.com`,
    password: "StrongPassword123!",
  };
}

export async function registerAndLoginViaUI(page: Page, user: TestUser): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Full Name").fill(user.fullName);
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByLabel("Confirm Password").fill(user.password);
  await page.getByRole("button", { name: "Sign Up" }).click();

  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText(/Account created successfully/i)).toBeVisible();

  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign In" }).click();

  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByText(`Welcome back, ${user.fullName}!`)).toBeVisible();
}
