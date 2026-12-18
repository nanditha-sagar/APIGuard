import { expect, test } from "@playwright/test";
import { BACKEND_URL, createUniqueUser, registerAndLoginViaUI } from "./fixtures";

test.describe("API Keys, Automatic ML Training, and Multi-User Isolation", () => {
  test("creates API key, ingests external batch, triggers auto-training, revokes key, and isolates User B", async ({
    browser,
    page,
    request,
  }) => {
    const userA = createUniqueUser("userA");
    await registerAndLoginViaUI(page, userA);

    // 1. Navigate to API Keys and generate a key
    await page.getByRole("link", { name: "API Keys" }).click();
    await expect(page).toHaveURL(/\/api-keys$/);

    await page.getByPlaceholder(/Key name/i).fill("E2E Gateway");
    await page.getByRole("button", { name: /Generate API Key/i }).click();

    await expect(page.getByText(/New API Key Created: E2E Gateway/i)).toBeVisible();
    const plaintextKey = (await page.locator("code").first().innerText()).trim();
    expect(plaintextKey.startsWith("apg_")).toBe(true);

    // 2. External batch ingestion of 15 logs using X-API-Key (triggers auto-training at threshold 15)
    const batchLogs = Array.from({ length: 15 }, (_, i) => ({
      method: "GET",
      endpoint: "/api/v1/products",
      status_code: 200,
      latency_ms: 100 + i,
      payload_size_bytes: 256,
      request_timestamp: new Date(Date.now() - i * 60_000).toISOString(),
    }));

    const batchRes = await request.post(`${BACKEND_URL}/api/v1/ingest/logs/batch`, {
      headers: { "X-API-Key": plaintextKey },
      data: { logs: batchLogs },
    });
    expect(batchRes.status()).toBe(201);
    const batchJson = await batchRes.json();
    expect(batchJson.accepted).toBe(15);

    // 3. ML Model page transitions to Loaded
    await page.getByRole("link", { name: "ML Model" }).click();
    await expect(page).toHaveURL(/\/model$/);
    await expect
      .poll(
        async () => {
          const btn = page.getByRole("button", { name: /Refresh Status/i });
          if (await btn.isEnabled()) {
            await btn.click();
            await expect(btn).toBeEnabled();
          }
          return await page.locator("body").innerText();
        },
        { timeout: 15_000, intervals: [500, 1000, 1000] }
      )
      .toContain("Loaded");

    // 4. Revoke the API key and verify external ingestion returns 401
    await page.getByRole("link", { name: "API Keys" }).click();
    await page.getByRole("button", { name: /Revoke/i }).first().click();
    await expect(page.getByText("Revoked")).toBeVisible();

    const revokedRes = await request.post(`${BACKEND_URL}/api/v1/ingest/logs`, {
      headers: { "X-API-Key": plaintextKey },
      data: batchLogs[0],
    });
    expect(revokedRes.status()).toBe(401);

    // 5. Multi-user isolation: User B in a fresh context sees zero data and Cold Start model
    const contextB = await browser.newContext();
    const pageB = await contextB.newPage();
    const userB = createUniqueUser("userB");
    await registerAndLoginViaUI(pageB, userB);

    await expect(pageB.getByText("0.00%")).toBeVisible();
    await expect(pageB.getByText("Cold Start (Rule-Based)")).toBeVisible();

    await pageB.getByRole("link", { name: "API Logs" }).click();
    await expect(pageB.getByText(/No API logs found/i)).toBeVisible();

    await pageB.getByRole("link", { name: "API Keys" }).click();
    await expect(pageB.getByText(/No API keys yet/i)).toBeVisible();

    await contextB.close();
  });
});
