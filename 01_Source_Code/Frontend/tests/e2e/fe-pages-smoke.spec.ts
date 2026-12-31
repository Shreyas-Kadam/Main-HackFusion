import { expect, test } from "@playwright/test";

test("public pages, favicon, and legal pages render cleanly without forbidden copy", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle("HackFusion | Civic Grievance Redressal Portal");
  await expect(page.getByRole("heading", { name: "Civic Grievance Redressal Portal" })).toBeVisible();
  const homeText = (await page.locator("body").innerText()) || "";
  expect(homeText).not.toContain("—");
  expect(homeText.toLowerCase()).not.toContain("made with ai");

  // Favicon returns SVG with 200
  const iconRes = await page.request.get("/icon.svg");
  expect(iconRes.status()).toBe(200);
  expect(iconRes.headers()["content-type"]).toContain("image/svg+xml");

  // Privacy Policy page
  await page.getByRole("link", { name: "Privacy Policy" }).first().click();
  await expect(page).toHaveURL(/\/privacy$/);
  await expect(page.getByRole("heading", { name: "Privacy Policy" })).toBeVisible();

  // Terms and Conditions page
  await page.getByRole("link", { name: "Terms and Conditions" }).first().click();
  await expect(page).toHaveURL(/\/terms$/);
  await expect(page.getByRole("heading", { name: "Terms and Conditions" })).toBeVisible();

  // Login page has legal links
  await page.goto("/auth/login");
  await expect(page.getByRole("link", { name: "Privacy Policy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
});

test("protected citizen, officer, and admin routes redirect unauthenticated visitors to login", async ({ page }) => {
  for (const route of ["/citizen/dashboard", "/officer/queue", "/admin/dashboard"]) {
    await page.goto(route);
    await expect(page).toHaveURL(/\/auth\/login/);
  }
});
