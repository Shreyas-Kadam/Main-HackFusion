import { test, expect } from "@playwright/test";

test.use({ storageState: "playwright/.auth/citizen.json" });

test("no grievance exists before citizen confirms submission", async ({ page, request }) => {
  // Arrange: citizen is onboarded (verified email + phone) and on the citizen panel.
  await page.goto("/citizen/grievances/new");

  const beforeCount = await request
    .get("/api/v1/grievances", { params: { limit: 100 } })
    .then((r) => r.json())
    .then((body) => body.data.items.length);

  // Act: fill the draft complaint but do NOT confirm.
  await page.getByLabel("complaint text").fill(
    "Water logging on Main Street near the bus stop for three days."
  );
  await page.getByRole("button", { name: /preview|confirm draft/i }).click();

  // Assertion: a draft/intake session may exist, but no final grievance record.
  await expect(page.getByText(/confirm before submitting/i)).toBeVisible();
  const afterDraftCount = await request
    .get("/api/v1/grievances", { params: { limit: 100 } })
    .then((r) => r.json())
    .then((body) => body.data.items.length);
  expect(afterDraftCount).toBe(beforeCount);

  // Act: citizen confirms the grievance.
  await page.getByRole("button", { name: /confirm submission/i }).click();

  // Assertion: a grievance record now exists with a tracking number.
  await expect(page.getByText(/tracking no/i)).toBeVisible();
  const afterConfirmCount = await request
    .get("/api/v1/grievances", { params: { limit: 100 } })
    .then((r) => r.json())
    .then((body) => body.data.items.length);
  expect(afterConfirmCount).toBe(beforeCount + 1);
});
