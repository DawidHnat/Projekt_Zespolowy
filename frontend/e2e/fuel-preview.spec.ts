import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
for (const theme of ["light", "dark"]) {
  test(`fuel preview at 320px with long names ${theme}`, async ({ page }) => {
    await page.goto("http://127.0.0.1:54174/e2e/fixtures/fuel-card.html");
    await page.locator("html").evaluate((root, theme) => root.setAttribute("data-theme",theme),theme);
    await expect(page.getByText("•••• •••• •••• 0012",{exact:true})).toBeVisible(); await expect(page.getByText("Brak daty ważności",{exact:true})).toBeVisible();
    expect(await page.locator(".fuel-preview").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
    expect((await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa"]).analyze()).violations).toEqual([]);
    await page.screenshot({path:test.info().outputPath(`fuel-preview-${theme}.png`)});
  });
}
