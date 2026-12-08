import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";
import { defaultPreferences } from "../src/app/preference-model";

function fixture(command: string) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", command], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
}
async function login(page: Page, section: string) {
  await page.goto(`/#${section}`);
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();
}
async function wallpaper(page: Page) {
  const prefs = defaultPreferences();
  const saved = await page.request.put("/api/v1/preferences/dashboard", {
    headers: { Origin: "http://127.0.0.1:54173" },
    data: { version: 0, value: { ...prefs, layouts: { dashboard: prefs.layouts.dashboard, map: prefs.layouts.map }, background: { ...prefs.background, kind: "preset", preset: "city", veil: 0 } } },
  });
  expect(saved.ok()).toBe(true);
  await page.reload();
  await expect(page.locator('.app-shell[data-background="true"]')).toBeVisible();
}
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}
test.beforeEach(async ({ page }) => {
  fixture("reset-case"); fixture("drivers-case");
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-188: driver layout controls stay in the shared heading without jumping on wallpaper", async ({ page }) => {
  await login(page, "drivers"); await wallpaper(page);
  const heading = page.locator(".page-heading");
  const edit = heading.getByRole("button", { name: "Edytuj układ", exact: true });
  await edit.scrollIntoViewIfNeeded();
  const before = await heading.boundingBox();
  await edit.click();
  await expect(heading.getByRole("button", { name: "Zapisz układ", exact: true })).toBeVisible();
  const after = await heading.boundingBox();
  expect(Math.abs(after!.y - before!.y)).toBeLessThan(3);
  expect(Math.abs(after!.height - before!.height)).toBeLessThan(3);
  await expect(page.getByRole("group", { name: "Moduły przeglądu kierowców" })).toBeVisible();
  await heading.getByRole("button", { name: "Anuluj", exact: true }).click();
  for (const theme of ["light", "dark"]) {
    await page.evaluate(value => document.documentElement.dataset.theme = value, theme);
    expect(await page.locator(".driver-page-actions").evaluate(el => getComputedStyle(el).backgroundColor)).not.toBe("rgba(0, 0, 0, 0)");
    await noOverflow(page);
    await page.screenshot({ path: test.info().outputPath(`drivers-${theme}.png`), fullPage: true });
  }
});

test("SCRUM-188: custom vehicle order survives filters, sorting, reload and a second browser", async ({ page, browser }) => {
  await login(page, "vehicles");
  const sort = page.getByRole("combobox", { name: "Sortowanie pojazdów", exact: true });
  await sort.selectOption("custom");
  await expect(page.getByRole("button", { name: "Przenieś: Auto kierowcy 02", exact: true })).toBeVisible();
  const tiles = page.locator(".vehicle-gallery-grid > article");
  await page.getByRole("button", { name: "Wcześniej: Auto kierowcy 02", exact: true }).click();
  await expect(tiles.first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 02");
  await page.getByRole("button", { name: "Przenieś: Auto kierowcy 02", exact: true }).press("ArrowRight");
  await expect(tiles.first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 01");
  if (test.info().project.name === "desktop") {
    const handle = await page.getByRole("button", { name: "Przenieś: Auto kierowcy 02", exact: true }).boundingBox();
    const target = await tiles.first().boundingBox();
    await page.mouse.move(handle!.x + 12, handle!.y + 12); await page.mouse.down();
    await page.mouse.move(target!.x + 100, target!.y + 100, { steps: 8 }); await page.mouse.up();
  } else {
    await page.getByRole("button", { name: "Wcześniej: Auto kierowcy 02", exact: true }).click();
  }
  await expect(tiles.first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 02");
  await expect.poll(async () => (await (await page.request.get("/api/v1/preferences/vehicles")).json()).value?.order?.length).toBe(20);
  const search = page.getByRole("searchbox", { name: "Szukaj pojazdu", exact: true });
  await search.fill("Auto kierowcy 01");
  await expect(tiles).toHaveCount(1);
  await search.fill("");
  await expect(tiles.first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 02");
  await sort.selectOption("name-desc"); await sort.selectOption("custom");
  await expect(tiles.first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 02");
  const firstId = await page.getByRole("article", { name: "Kafelek Auto kierowcy 02", exact: true }).getAttribute("data-vehicle-id");
  await expect.poll(async () => {
    const saved = (await (await page.request.get("/api/v1/preferences/vehicles")).json()).value;
    return { sort: saved?.sort, firstId: saved?.order?.[0], query: saved?.filters?.q };
  }).toEqual({ sort: "custom", firstId, query: "" });
  await page.reload();
  await expect(sort).toHaveValue("custom");
  await expect(tiles.first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 02");
  const context = await browser.newContext({ baseURL: "http://127.0.0.1:54173", viewport: { width: 1440, height: 1000 } });
  try {
    const other = await context.newPage(); await login(other, "vehicles");
    await expect(other.locator(".vehicle-gallery-grid > article").first()).toHaveAttribute("aria-label", "Kafelek Auto kierowcy 02");
  } finally { await context.close(); }
  await page.getByRole("button", { name: "Szczegóły: Auto kierowcy 02", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Auto kierowcy 02", exact: true });
  await expect(dialog).toBeVisible();
  const bounds = await dialog.boundingBox();
  expect(bounds!.width).toBeGreaterThan(test.info().project.name === "desktop" ? 1000 : 350);
  await page.screenshot({ path: test.info().outputPath("vehicle.png") });
  await noOverflow(page);
});

test("SCRUM-188: analytics and mileage remain readable on wallpaper in both themes", async ({ page }) => {
  fixture("clear-history-case"); fixture("import-history-case");
  await login(page, "analytics"); await wallpaper(page);
  await page.getByRole("button", { name: "Wczoraj", exact: true }).click();
  await page.getByRole("button", { name: "Pojazdy do porównania: Wybierz pojazd", exact: true }).click();
  await page.getByRole("searchbox", { name: "Szukaj pojazdu", exact: true }).fill("Pojazd E2E");
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await page.getByRole("button", { name: "Dodaj do porównania", exact: true }).click();
  await expect(page.getByRole("region", { name: "Tabela wykorzystania" })).toContainText("12,345 km");
  for (const theme of ["light", "dark"]) {
    await page.evaluate(value => document.documentElement.dataset.theme = value, theme);
    await page.screenshot({ path: test.info().outputPath(`analytics-${theme}.png`), fullPage: true });
    await noOverflow(page);
  }
  await page.goto("/#mileage");
  await page.getByRole("button", { name: "Wczoraj", exact: true }).click();
  await page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true }).click();
  await page.getByRole("searchbox", { name: "Szukaj pojazdu", exact: true }).fill("Pojazd E2E");
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await expect(page.getByRole("region", { name: "Podsumowanie ewidencji" })).toBeVisible();
  expect(await page.locator(".mileage-selected-heading").evaluate(el => getComputedStyle(el).backgroundColor)).not.toBe("rgba(0, 0, 0, 0)");
  for (const theme of ["light", "dark"]) {
    await page.evaluate(value => document.documentElement.dataset.theme = value, theme);
    await page.screenshot({ path: test.info().outputPath(`mileage-${theme}.png`), fullPage: true });
    await noOverflow(page);
  }
});
