import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("card purchases keep categories, amount bases and failed pages distinct", async ({ page }) => {
  let fails = true;
  await page.route("**/api/v1/fuel-cards/*/purchases?*", route => {
    const number = new URL(route.request().url()).searchParams.get("page");
    if (number === "2" && fails) return route.fulfill({ status: 503, json: { error: { code: "UNAVAILABLE" } } });
    return route.fulfill({ json: { total: 11, page: Number(number), page_size: 10, items: [{
      id: "synthetic-purchase", occurred_at: "2026-01-05T08:00:00Z", product: number === "2" ? "Karta techniczna" : "AdBlue",
      category: number === "2" ? "other" : "adblue", quantity: "10", unit: number === "2" ? "SZT" : "L",
      amount: "65", billed_amount: number === "2" ? null : "63", currency: "PLN", amount_basis: number === "2" ? "gross" : "source_unspecified", station: "Synthetic station",
    }] } });
  });
  await page.goto("http://127.0.0.1:54174/e2e/fixtures/fuel-purchases.html");
  await expect(page.getByRole("heading", { name: "Zakupy paliwa i pozostałe transakcje" })).toBeVisible();
  await expect(page.locator(".fuel-purchase-list")).toContainText("AdBlue · 10 L");
  await expect(page.locator(".fuel-purchase-list")).toContainText("Kwota zafakturowana: 63 PLN");
  await expect(page.locator(".fuel-purchase-list")).toContainText("podstawa kwoty nieokreślona");
  await page.getByRole("button", { name: "Następna strona: Zakupy karty", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Nie można pobrać zakupów");
  await expect(page.locator(".fuel-purchase-list")).toHaveCount(0);
  fails = false;
  await page.getByRole("button", { name: "Ponów odczyt zakupów", exact: true }).click();
  await expect(page.locator(".fuel-purchase-list")).toContainText("Karta techniczna · 10 SZT");
  await expect(page.locator(".fuel-purchase-list")).toContainText("brutto");
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: test.info().outputPath("fuel-purchases.png") });
});
