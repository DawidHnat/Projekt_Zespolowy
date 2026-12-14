import { execFileSync } from "node:child_process";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const python = process.env.E2E_PYTHON || "python3";
const env = { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" };
function report(overlap = false) {
  return { name: "synthetic-january.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: execFileSync(python, ["tests/trip_upload_fixture.py", ...(overlap ? ["overlap"] : [])], { cwd: "../backend", env }) };
}
test.beforeEach(async ({ page }) => {
  execFileSync(python, ["tests/e2e_server.py", "reset-case"], { cwd: "../backend", env, stdio: "pipe" });
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.goto("/#mileage");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await page.locator(".trip-import > summary").click();
});

test("XLSX preview, real commit, history selection and repeat without duplicates", async ({ page }) => {
  const file = report();
  await page.getByLabel("Raporty XLSX", { exact: false }).setInputFiles(file);
  await page.getByRole("button", { name: "Przygotuj podgląd", exact: true }).click();
  const plan = page.getByRole("region", { name: "Podgląd importu tras", exact: true });
  await expect(plan).toContainText("Nowe przejazdy");
  await expect(page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true })).toBeEnabled();
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
  await page.screenshot({ path: test.info().outputPath("trip-import-preview.png"), fullPage: true });
  await page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true }).click();
  await expect(page.locator(".trip-import")).toContainText("Import zakończony. Nowe przejazdy: 1");
  await expect(page.getByRole("region", { name: "Historia z raportów WEBFLEET", exact: true })).toContainText("1 zapisanych przejazdów");
  await page.getByRole("button", { name: "Pokaż ostatni dostępny okres", exact: true }).click();
  await expect(page.getByRole("list", { name: "Przejazdy w ewidencji", exact: true })).toContainText("Synthetic start");
  await page.getByLabel("Raporty XLSX", { exact: false }).setInputFiles(file);
  await page.getByRole("button", { name: "Przygotuj podgląd", exact: true }).click();
  await page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true }).click();
  await expect(page.locator(".trip-import")).toContainText("Ta partia była już zaimportowana");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("overlap blocks commit until omission and a new preview; failure retains files", async ({ page }) => {
  await page.getByLabel("Raporty XLSX", { exact: false }).setInputFiles(report(true));
  await page.getByRole("button", { name: "Przygotuj podgląd", exact: true }).click();
  await expect(page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true })).toBeDisabled();
  await page.getByRole("checkbox", { name: /Pomiń: plik 1, wiersz 3/ }).check();
  await expect(page.locator(".trip-import")).toContainText("Zmieniono ustawienia");
  await page.getByRole("button", { name: "Przygotuj podgląd", exact: true }).click();
  await expect(page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true })).toBeEnabled();
  await page.route("**/api/v1/trips/file-imports/commit", route => route.fulfill({ status: 503, json: { error: { code: "UNAVAILABLE" } } }));
  await page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true }).click();
  await expect(page.locator(".trip-import")).toContainText("Nie udało się potwierdzić importu");
  await expect(page.locator(".trip-import-file-list")).toContainText("synthetic-january.xlsx");
  await expect(page.getByRole("button", { name: "Zatwierdź import przejazdów", exact: true })).toBeDisabled();
});
