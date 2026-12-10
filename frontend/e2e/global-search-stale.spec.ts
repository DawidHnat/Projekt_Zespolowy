import { test, expect } from "@playwright/test";

test("SCRUM-205: blocks Enter navigation on stale, errored, or hidden search results", async ({ page }) => {
  let releaseDelayed: () => void = () => {};
  const delayedResponse = new Promise<void>((resolve) => {
    releaseDelayed = resolve;
  });

  await page.route("**/api/v1/search?*", async (route) => {
    const url = new URL(route.request().url());
    const q = url.searchParams.get("q") ?? "";
    if (q === "alfa") {
      await route.fulfill({
        json: {
          query: "alfa",
          cards_available: false,
          drivers: [],
          cards: [],
          vehicles: [{ id: "syn-alfa", name: "ALFA 01", license_plate: "GD 10001" }],
        },
      });
      return;
    }
    if (q === "beta") {
      await delayedResponse;
      await route.fulfill({
        status: 500,
        json: { error: { code: "INTERNAL_ERROR", message: "Synthetic error" } },
      });
      return;
    }
    await route.fulfill({
      json: { query: q, cards_available: false, drivers: [], cards: [], vehicles: [] },
    });
  });

  await page.goto("/");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();

  const input = page.getByRole("searchbox", { name: "Wyszukiwanie globalne" });
  await expect(input).toBeVisible();
  const initialHash = new URL(page.url()).hash;

  // 1. Search A ("alfa") -> visible result.
  await input.fill("alfa");
  const results = page.getByRole("region", { name: "Wyniki wyszukiwania globalnego" });
  await expect(results.getByRole("button")).toHaveCount(1);

  // 2. Change to B ("beta") with delayed response -> pressing Enter must NOT navigate to A.
  await input.fill("beta");
  await expect(results.getByRole("status")).toContainText("Wyszukiwanie");
  await input.press("Enter");
  expect(new URL(page.url()).hash).toBe(initialHash);

  // 3. Release B with 500 error -> pressing Enter must NOT navigate to A.
  releaseDelayed();
  await expect(results.getByRole("alert")).toBeVisible();
  await input.press("Enter");
  expect(new URL(page.url()).hash).toBe(initialHash);

  // 4. Search A again, close with Escape -> pressing Enter must NOT navigate while hidden.
  await input.fill("alfa");
  await expect(results.getByRole("button")).toHaveCount(1);
  await input.press("Escape");
  await expect(results).toHaveCount(0);
  await input.press("Enter");
  expect(new URL(page.url()).hash).toBe(initialHash);
});
