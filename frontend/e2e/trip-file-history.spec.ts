import { execFileSync } from "node:child_process";
import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

function fixture(name: string) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", name], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
}
test("imported XLSX history opens its real 2026 period and protects a dirty annotation", async ({ page }) => {
  fixture("reset-case"); fixture("file-import-case");
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.goto("/#mileage");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  const history = page.getByRole("region", { name: "Historia z raportów WEBFLEET", exact: true });
  await expect(history).toContainText("2 zapisanych przejazdów");
  const open = history.getByRole("button", { name: "Pokaż ostatni dostępny okres", exact: true });
  await open.click();
  await expect(page.getByRole("list", { name: "Przejazdy w ewidencji", exact: true }).getByRole("listitem")).toHaveCount(2);
  await expect(page.getByText("Pliki XLSX · przejazdy 2 · dni 2.", { exact: false })).toBeVisible();
  await expect(page.getByText("Synthetic file start", { exact: true }).first()).toBeVisible();
  const first = page.locator(".mileage-trip-row").first();
  await first.getByRole("button", { name: /^Edytuj: Cel przejazdu/ }).click();
  const purpose = page.getByRole("textbox", { name: /Cel przejazdu/ });
  await purpose.fill("Synthetic imported purpose");
  await expect(open).toBeDisabled();
  await expect(history.getByRole("combobox")).toBeDisabled();
  await page.getByRole("button", { name: "Zapisz zmiany", exact: true }).click();
  await expect(open).toBeEnabled();
  const check = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(check.violations).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: test.info().outputPath("trip-file-history.png"), fullPage: true });
});
