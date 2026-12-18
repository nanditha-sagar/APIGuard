import { expect, test } from "@playwright/test";
import { createUniqueUser, registerAndLoginViaUI } from "./fixtures";

test.describe("Logs, SSE Notifications, Preferences, Analytics, Insights, and Test Cases", () => {
  test("ingests anomaly via UI, receives real-time notification, inspects insights, generates test case, and filters analytics", async ({
    page,
  }) => {
    const user = createUniqueUser("workflow");
    await registerAndLoginViaUI(page, user);

    // 1. Go to API Logs and ingest an anomalous 500 request via modal
    await page.getByRole("link", { name: "API Logs" }).click();
    await expect(page).toHaveURL(/\/logs$/);

    await page.getByRole("button", { name: /Ingest Log/i }).click();
    await page.getByRole("button", { name: "Submit Log" }).click();
    await expect(page.getByText(/Anomaly: YES/i)).toBeVisible();
    await page.getByRole("button", { name: "Close" }).click();

    // Verify log row appears in table
    await expect(page.getByText("/api/v1/users").first()).toBeVisible();

    // 2. Real-time SSE notification arrives in NotificationCenter
    const badge = page.getByTestId("unread-badge");
    await expect(badge).toHaveText("1");

    await page.getByLabel("Open notifications").click();
    await expect(page.getByText(/Server Errors: POST \/api\/v1\/users/i)).toBeVisible();

    // Mark notification as read
    await page.getByText(/Server Errors: POST \/api\/v1\/users/i).click();
    await expect(badge).toHaveCount(0);

    // 3. Configure notification preferences and verify persistence after reload
    await page.getByLabel("Notification preferences").click();
    const serverErrorsCheckbox = page
      .locator("label", { hasText: "Server Errors" })
      .locator('input[type="checkbox"]');
    await serverErrorsCheckbox.uncheck();
    await page.getByRole("button", { name: "Save Preferences" }).click();
    await expect(page.getByText("Preferences saved")).toBeVisible();

    await page.reload();
    await page.getByLabel("Open notifications").click();
    await page.getByLabel("Notification preferences").click();
    await expect(
      page.locator("label", { hasText: "Server Errors" }).locator('input[type="checkbox"]')
    ).not.toBeChecked();

    // 4. Anomalies page -> detail drawer -> Explainable Insights -> Generate Test Case
    await page.getByRole("link", { name: "Anomalies" }).click();
    await expect(page).toHaveURL(/\/anomalies$/);
    await page.locator("tbody tr").first().click();

    await expect(page.getByText("Explainable Insights")).toBeVisible();
    await expect(page.getByText("Response Latency vs Baseline")).toBeVisible();

    await page.getByRole("button", { name: /Generate Test Case/i }).click();
    await expect(page.getByText(/5xx regression test/i)).toBeVisible();

    // 5. Test Cases page displays generated test case
    await page.getByRole("link", { name: "Test Cases" }).click();
    await expect(page).toHaveURL(/\/test-cases$/);
    await expect(page.getByText(/5xx regression test/i)).toBeVisible();

    // 6. Analytics page time-range filtering
    await page.getByRole("link", { name: "Analytics" }).click();
    await expect(page).toHaveURL(/\/analytics$/);
    await expect(page.getByText("/api/v1/users").first()).toBeVisible();
    await page.getByRole("button", { name: "7 Days" }).click();
    await expect(page.getByText("Requests (7d)")).toBeVisible();
  });
});
