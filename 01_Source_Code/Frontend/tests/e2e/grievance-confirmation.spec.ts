import { test, expect, type Page } from "@playwright/test";

const BASE_URL = process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000";
test.use({ baseURL: BASE_URL });

async function setAuthToken(page: Page, token: string, role: "citizen" | "officer" | "admin") {
  await page.goto("/auth/login");
  await page.evaluate(
    ({ t, r }) => {
      localStorage.setItem("hf_access_token", t);
      localStorage.setItem("hf_user_role", r);
    },
    { t: token, r: role }
  );
}

test("citizen submits grievance, officer updates status, citizen tracks read-only", async ({
  page,
}) => {
  test.setTimeout(60000);
  await setAuthToken(page, "mock-dev-token", "citizen");
  await page.goto("/citizen/grievances/new");

  const complaintInput = page.locator("textarea");
  await complaintInput.waitFor({ state: "visible", timeout: 15000 });
  await complaintInput.fill(
    "Illegal encroachment blocking Main Street near the bus stop for three days."
  );

  await page.getByRole("button", { name: /^submit$/i }).click();
  await expect(page.getByText(/confirm your grievance/i)).toBeVisible({ timeout: 15000 });

  await page.getByLabel(/category/i).selectOption("C007");
  await page.getByRole("button", { name: /confirm & submit/i }).click();
  await expect(page.getByRole("heading", { name: /tracking number/i })).toBeVisible({
    timeout: 15000,
  });

  const trackingText = await page.getByText(/HF-\d{8}-[A-Z0-9]+/).first().textContent();
  expect(trackingText).toBeTruthy();
  const trackingNo = trackingText!.trim();

  await page.getByRole("link", { name: /view grievance details/i }).click();
  await expect(page.getByText(trackingNo)).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(/read-only for citizens/i)).toBeVisible();
  const grievanceUrl = page.url();

  // Officer advances status through valid workflow transitions
  await setAuthToken(page, "mock-officer-token", "officer");
  await page.goto("/officer/queue");
  await expect(page.getByText(trackingNo)).toBeVisible({ timeout: 15000 });
  await page.getByRole("link", { name: trackingNo }).first().click();
  await expect(page.getByText(trackingNo)).toBeVisible({ timeout: 15000 });

  const statusSelect = page.locator("#officer-status-select");
  await statusSelect.waitFor({ state: "visible", timeout: 10000 });
  const options = await statusSelect.locator("option").allTextContents();
  const target = options.includes("IN_REVIEW")
    ? "IN_REVIEW"
    : options.includes("ASSIGNED")
    ? "ASSIGNED"
    : options.includes("IN_PROGRESS")
    ? "IN_PROGRESS"
    : "";
  expect(target).not.toBe("");
  await statusSelect.selectOption(target);
  await page.locator("#officer-status-select").locator("xpath=ancestor::form[1]").getByRole("button", { name: /submit/i }).click();
  await expect(page.getByText(target).first()).toBeVisible({ timeout: 10000 });

  // Citizen sees updated status read-only
  await setAuthToken(page, "mock-dev-token", "citizen");
  await page.goto(grievanceUrl);
  await expect(page.getByText(target).first()).toBeVisible({ timeout: 15000 });
  await expect(page.getByRole("button", { name: /mark as resolved|dispute/i })).toHaveCount(0);
});

test("citizen cannot access officer or admin routes", async ({ page }) => {
  await setAuthToken(page, "mock-dev-token", "citizen");

  await page.goto("/officer/queue");
  await expect(page.getByText(/access denied/i)).toBeVisible({ timeout: 15000 });

  await page.goto("/admin/dashboard");
  await expect(page.getByText(/access denied/i)).toBeVisible({ timeout: 15000 });
});

test("admin can view real dashboard KPIs, audit logs, and system health", async ({
  page,
}) => {
  await setAuthToken(page, "mock-admin-token", "admin");

  await page.goto("/admin/dashboard");
  await expect(page.getByRole("heading", { name: /admin control panel/i })).toBeVisible({
    timeout: 15000,
  });

  await page.goto("/admin/audit-logs");
  await expect(page.getByRole("heading", { name: /audit logs/i })).toBeVisible({
    timeout: 15000,
  });

  await page.goto("/admin/system-health");
  await expect(page.getByRole("heading", { name: /system health/i })).toBeVisible({
    timeout: 15000,
  });
  await expect(page.getByText(/llm mode/i)).toBeVisible();
});
