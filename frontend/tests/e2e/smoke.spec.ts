import { test, expect } from "@playwright/test";

test("public routes render cleanly with zero console errors, legal links, and favicon", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.goto("/");
  await expect(page).toHaveTitle(/HackFusion/);
  await expect(page.getByRole("link", { name: /privacy policy/i }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /terms and conditions/i }).first()).toBeVisible();

  const bodyText = await page.locator("body").innerText();
  expect(bodyText).not.toContain("\u2014");
  expect(bodyText).not.toMatch(/made with ai/i);

  const iconRes = await page.request.get("/icon.svg");
  expect(iconRes.status()).toBe(200);
  expect(iconRes.headers()["content-type"]).toContain("image/svg+xml");

  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: /privacy policy/i })).toBeVisible();

  await page.goto("/terms");
  await expect(page.getByRole("heading", { name: /terms and conditions/i })).toBeVisible();

  await page.goto("/auth/login");
  await expect(page.getByRole("link", { name: /privacy policy/i })).toBeVisible();
  await expect(page.getByRole("link", { name: /terms and conditions/i })).toBeVisible();

  expect(consoleErrors).toEqual([]);
  expect(pageErrors).toEqual([]);
});

test("OAuth callback blocks cross-origin open redirects", async ({ request }) => {
  const res = await request.get("/auth/callback?next=//evil.com", {
    maxRedirects: 0,
  });
  expect(res.status()).toBe(307);
  const location = res.headers()["location"] || "";
  expect(location).not.toContain("evil.com");
  expect(location.endsWith("/")).toBe(true);
});

test("responsive mobile viewport has no horizontal overflow on public pages", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/", "/privacy", "/terms", "/auth/login"]) {
    await page.goto(path);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    );
    expect(overflow, `Horizontal overflow detected on ${path}`).toBe(false);
  }
});
