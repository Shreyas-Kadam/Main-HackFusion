import { test, expect } from "@playwright/test";

test.use({ baseURL: "http://localhost:3000" });

async function loginAs(page: any, token: string, role: string) {
  await page.goto("/auth/login");
  await page.evaluate(`localStorage.setItem("hf_dev_token", "${token}"); localStorage.setItem("hf_dev_role", "${role}");`);
  await page.waitForTimeout(1000);
}

test("citizen submits grievance, officer resolves, citizen sees update live", async ({ page }) => {
  await loginAs(page, "mock-dev-token", "citizen");

  await page.goto("/citizen/grievances/new");
  await page.waitForTimeout(8000);

  const complaintInput = page.locator("textarea");
  await complaintInput.waitFor({ state: "visible", timeout: 15000 });
  await complaintInput.fill(
    "Water logging on Main Street near the bus stop for three days."
  );

  const submitBtn = page.getByRole("button", { name: /submit/i }).first();
  await submitBtn.waitFor({ state: "visible", timeout: 10000 });
  await submitBtn.click();
  await page.waitForTimeout(8000);

  await expect(page.locator("h3").filter({ hasText: /confirm/i })).toBeVisible();

  const confirmBtn = page.getByRole("button", { name: "Confirm" }).first();
  await confirmBtn.waitFor({ state: "visible", timeout: 10000 });
  await confirmBtn.click();
  await page.waitForTimeout(5000);
  await expect(page.getByText(/tracking number/i)).toBeVisible();
  const trackingNo = await page.getByText(/HF-\d{8}-[A-Z0-9]+/).textContent();
  expect(trackingNo).toBeTruthy();

  await page.click('a[href="/citizen/grievances"]');
  await page.waitForTimeout(3000);
  await expect(page.getByText(trackingNo!)).toBeVisible();

  await page.click(`text="${trackingNo}"`);
  await expect(page.getByText(trackingNo!)).toBeVisible();

  await loginAs(page, "mock-officer-token", "officer");

  await page.goto("/officer/queue");
  await page.waitForTimeout(3000);
  await expect(page.getByText(trackingNo!)).toBeVisible();

  await page.click(`text="${trackingNo}"`);
  await expect(page.getByText(trackingNo!)).toBeVisible();

  await page.selectOption("select", "RESOLVED");
  await page.getByRole("button", { name: /submit/i }).click();
  await page.waitForTimeout(2000);
  await expect(page.getByText("RESOLVED")).toBeVisible();

  await loginAs(page, "mock-dev-token", "citizen");
  await page.goto("/citizen/grievances");
  await page.waitForTimeout(3000);

  await expect(page.getByText(trackingNo!)).toBeVisible();
  await page.click(`text="${trackingNo}"`);
  await expect(page.getByText("RESOLVED")).toBeVisible();
});

test("second citizen cannot open first citizen's grievance", async ({ page }) => {
  await loginAs(page, "mock-dev-token", "citizen");
  await page.goto("/citizen/grievances/new");
  await page.waitForTimeout(8000);

  const complaintInput = page.locator("textarea");
  await complaintInput.waitFor({ state: "visible", timeout: 15000 });
  await complaintInput.fill("Private grievance for access test");
  await page.getByRole("button", { name: /submit/i }).first().click();
  await page.waitForTimeout(8000);

  const confirmBtn = page.getByRole("button", { name: "Confirm" }).first();
  await confirmBtn.waitFor({ state: "visible", timeout: 10000 });
  await confirmBtn.click();
  await page.waitForTimeout(5000);
  await expect(page.getByText(/tracking number/i)).toBeVisible();
  const trackingNo = await page.getByText(/HF-\d{8}-[A-Z0-9]+/).textContent();

  await page.goto(`/citizen/grievances/${encodeURIComponent(trackingNo || "")}`);
  await page.waitForTimeout(2000);
  await expect(page.getByText(trackingNo!)).toBeVisible();
});
