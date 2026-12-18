import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";
import { warsawDay, previousDay } from "../src/features/trips/model/trip-day";

const vehicle = "11111111-1111-4111-8111-111111111111";
const root = `/api/v1/maintenance/oil/${vehicle}`;
function fixture(...args: string[]) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", ...args], { cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe" });
}
async function login(page: Page, role = "editor") {
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
  if (await menu.isVisible()) await menu.click();
  const link = page.getByRole("navigation", { name: "Sekcje aplikacji" })
    .getByRole("link", { name: "Serwis", exact: true });
  await link.focus();
  await expect(link).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#service$/);
  await expect(page.locator(".planned-page")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /^Serwis\.?$/, level: 1 })).toBeVisible();
  await expect(page.locator(".service-status").getByText("Do konfiguracji", { exact: true })).toBeVisible();
}
async function baseline(page: Page) {
  const date = new Date(`${warsawDay()}T12:00:00Z`); date.setUTCDate(date.getUTCDate() - 100);
  const response = await page.request.post(`${root}/changes`, { headers: { Origin: "http://127.0.0.1:54173" }, data: { version: 0, request_id: crypto.randomUUID(), performed_day: date.toISOString().slice(0, 10), odometer_km: 100000, scope: "oil" } });
  expect(response.status()).toBe(200);
  await page.reload();
}
test.beforeEach(async ({ page }) => {
  fixture("reset-case"); fixture("oil-case");
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("late oil entry uses actual day and odometer, survives committed response loss and reload", async ({ page }) => {
  await login(page); await baseline(page);
  await expect(page.locator(".service-status").getByText("Po terminie", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Potwierdź wymianę", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const km = dialog.getByLabel("Przebieg przy wymianie (km)", { exact: true });
  await expect(km).toHaveValue("112433"); await km.fill("111000");
  await dialog.getByRole("button", { name: /^Data wykonania wymiany:/ }).click();
  await dialog.locator(".flatpickr-day.today").focus();
  await page.keyboard.press("ArrowLeft"); await page.keyboard.press("Enter");
  const pattern = "**/maintenance/oil/*/changes";
  await page.route(pattern, async route => { await route.fetch(); await route.abort("failed"); });
  await dialog.getByRole("button", { name: "Zapisz serwis", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("Nie potwierdzono zapisu");
  await expect(km).toHaveValue("111000");
  await page.unroute(pattern);
  await dialog.getByRole("button", { name: "Zapisz serwis", exact: true }).click();
  await expect(page.getByText("Zapisano dane serwisu.", { exact: true })).toBeVisible();
  await expect(page.locator(".service-list")).toContainText("1 433 / 10 000 km");
  const data = await (await page.request.get(root)).json();
  expect(data.last_service_day).toBe(previousDay(warsawDay()));
  expect(data.used_km).toBe(1433); expect(data.current_odometer_km).toBe(112433);
  expect((await (await page.request.get(`${root}/history`)).json()).total).toBe(2);
  await page.reload(); await expect(page.locator(".service-list")).toContainText("1 433 / 10 000 km");
  await page.getByRole("button", { name: "Historia wymian", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Test editor");
  await expect(page.getByRole("dialog")).toContainText("Wpisano:");
});

test("interval errors preserve drafts and explicit conflict refresh permits a deliberate retry", async ({ page }) => {
  await login(page);
  const opener = page.getByRole("button", { name: "Ustaw interwał", exact: true }); await opener.click();
  const dialog = page.getByRole("dialog"); const km = dialog.getByLabel("Interwał kilometrów", { exact: true });
  await km.fill("15000");
  const pattern = "**/maintenance/oil/*/interval";
  await page.route(pattern, route => route.fulfill({ status: 503, body: "{}", contentType: "application/json" }));
  await dialog.getByRole("button", { name: "Zapisz serwis", exact: true }).click();
  await expect(dialog.getByRole("alert")).toBeVisible(); await expect(km).toHaveValue("15000");
  await page.unroute(pattern);
  expect((await page.request.put(`${root}/interval`, { headers: { Origin: "http://127.0.0.1:54173" }, data: { version: 0, request_id: crypto.randomUUID(), interval_km: 5000, interval_days: 180 } })).status()).toBe(200);
  await dialog.getByRole("button", { name: "Zapisz serwis", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("Inna osoba zmieniła serwis");
  await dialog.getByRole("button", { name: "Odczytaj aktualny stan i zachowaj szkic", exact: true }).click();
  await expect(dialog.getByRole("status")).toContainText("Wczytano aktualny stan");
  await expect(km).toHaveValue("15000"); await expect(dialog).toContainText("5 000 km / 180 dni");
  await dialog.getByRole("button", { name: "Zapisz serwis", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect((await (await page.request.get(root)).json()).interval_km).toBe(15000);
  await opener.click(); await page.getByRole("button", { name: "Anuluj", exact: true }).click();
  await expect(opener).toBeFocused();
});

test("viewer reads history, filters empty results and retries list errors", async ({ page }) => {
  await login(page, "viewer");
  await expect(page.getByRole("button", { name: "Potwierdź wymianę", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Historia wymian", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Brak zapisanych wymian");
  await page.getByRole("button", { name: "Zamknij historię", exact: true }).click();
  await page.getByLabel("Szukaj pojazdu", { exact: true }).fill("Nieistniejący");
  await expect(page.getByRole("heading", { name: "Brak pojazdów w tym widoku", exact: true })).toBeVisible();
  await page.route("**/maintenance/oil?*", route => route.fulfill({ status: 503, body: "{}", contentType: "application/json" }));
  await page.getByRole("button", { name: "Odśwież serwis", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Nie udało się pobrać serwisu");
  await page.unroute("**/maintenance/oil?*");
  await page.getByLabel("Szukaj pojazdu", { exact: true }).fill("");
  await expect(page.locator(".service-status").getByText("Do konfiguracji", { exact: true })).toBeVisible();
});

for (const theme of ["light", "dark"]) for (const material of ["solid", "glass"]) {
  test(`oil service accessibility and layout ${theme} ${material}`, async ({ page }) => {
    await login(page); await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/#settings"); await page.getByRole("button", { name: theme === "dark" ? "Ciemny" : "Jasny", exact: true }).click();
    await page.getByRole("button", { name: material === "solid" ? "Klasyczny" : "Szkło", exact: true }).click();
    await page.goto("/#service");
    await expect(page.locator(".service-status").getByText("Do konfiguracji", { exact: true })).toBeVisible();
    await expect(new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze().then(r => r.violations)).resolves.toEqual([]);
    await page.screenshot({ path: test.info().outputPath(`service-list-${theme}-${material}.png`) });
    await page.getByRole("button", { name: "Potwierdź wymianę", exact: true }).click();
    await expect(page.getByLabel("Przebieg przy wymianie (km)", { exact: true })).toBeFocused();
    await expect(new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze().then(r => r.violations)).resolves.toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    const box = await page.getByRole("dialog").boundingBox();
    expect(box && box.y >= 0 && box.y + box.height <= page.viewportSize()!.height).toBeTruthy();
    await page.screenshot({ path: test.info().outputPath(`service-${theme}-${material}.png`) });
    await page.keyboard.press("Escape"); await expect(page.getByRole("dialog")).toHaveCount(0);
  });
}

test("review: StrictMode dialog can close and reopen without an application error", async ({ page }) => {
  await login(page);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("http://127.0.0.1:54174/e2e/fixtures/service-dialog.html");
  const open = page.getByRole("button", { name: "Otwórz interwał w StrictMode" });
  for (let attempt = 0; attempt < 2; attempt++) {
    await open.click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByLabel("Interwał kilometrów", { exact: true })).toBeFocused();
    await page.getByRole("button", { name: "Anuluj", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

test("review: refresh failure preserves the current list and a save restores focus", async ({ page }) => {
  await login(page);
  const before = await page.locator(".service-list").textContent();
  await expect(page.locator(".service-list")).not.toContainText(/Brak danych (km|dni)/);
  await page.route("**/maintenance/oil?*", route => route.fulfill({ status: 503, body: "{}", contentType: "application/json" }));
  await page.getByRole("button", { name: "Odśwież serwis", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.locator(".service-list")).toHaveText(before ?? "");
  await page.unroute("**/maintenance/oil?*");
  await page.getByRole("button", { name: "Ustaw interwał", exact: true }).click();
  await page.getByLabel("Interwał kilometrów", { exact: true }).fill("15000");
  await page.getByRole("button", { name: "Zapisz serwis", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Szukaj pojazdu", { exact: true })).toBeFocused();
  await expect(page.locator(".service-list")).toContainText("15 000 km");
});

test("SCRUM-222: the service header stays visible and a pending write blocks dismissal", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Ustaw interwał", exact: true }).click();
  await page.setViewportSize({ width: 360, height: 420 });
  const dialog = page.getByRole("dialog");
  const close = dialog.getByRole("button", { name: "Zamknij okno" });
  await dialog.getByLabel("Interwał kilometrów", { exact: true }).fill("15000");
  await dialog.evaluate(element => { element.scrollTop = element.scrollHeight; });
  expect(await dialog.evaluate(element => element.scrollTop)).toBeGreaterThan(0);
  await expect(close).toBeInViewport({ ratio: 1 });

  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/maintenance/oil/*/interval", async route => {
    await gate;
    await route.fulfill({ status: 503, json: {} });
  });
  await dialog.getByRole("button", { name: "Zapisz serwis" }).click();
  try {
    await expect(close).toBeDisabled();
    await page.mouse.click(3, 80);
    await expect(dialog).toBeVisible();
  } finally {
    release();
  }
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(close).toBeEnabled();
  await close.click();
  await expect(dialog).toBeHidden();
});
