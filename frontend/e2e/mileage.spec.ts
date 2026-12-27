import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

// SCRUM-27: the active mileage view (period, partial data, read error). Synthetic data only.

function fixture(command: string) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", command], {
    cwd: "../backend",
    env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
    stdio: "pipe",
  });
}

function warsawToday() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  const get = (type: string) => parts.find(part => part.type === type)!.value;
  return { year: get("year"), month: get("month"), day: get("day") };
}

const trip = (id: string, distance: number | null, purpose: string | null) => ({
  id,
  vehicle_id: "11111111-1111-4111-8111-111111111111",
  start_at: "2026-11-03T08:00:00Z",
  end_at: "2026-11-03T09:00:00Z",
  distance_km: distance,
  duration_seconds: 3600,
  annotation: { purpose, description: null, version: 2, updated_at: null, updated_by: null },
  geometry: null,
});

const partial = {
  items: [trip("aaaaaaaa-0000-4000-8000-000000000001", 12.5, "Dostawa"), trip("aaaaaaaa-0000-4000-8000-000000000002", null, null)],
  total: 2,
  page: 1,
  page_size: 10,
  summary: { known_km: 12.5, missing_purpose: 1, missing_distance: 1 },
  coverage: {
    basis: "report_end_day", state: "partial", requested_days: 27,
    covered_days: ["2026-11-03"], failed_days: [], last_success_at: "2026-11-04T00:00:00Z",
  },
};

async function openMileage(page: Page, login = "e2e-editor") {
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill(login);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
  if (await menu.isVisible()) await menu.click();
  // Active module: no "Planowane" suffix in the accessible name.
  const mileageLink = page.getByRole("navigation", { name: "Sekcje aplikacji" })
    .getByRole("link", { name: "Ewidencja przebiegu", exact: true });
  await mileageLink.focus();
  await expect(mileageLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: /^Ewidencja przebiegu\.?$/ })).toBeVisible();
  await expect(page.locator(".planned-page")).toHaveCount(0);
}

test.beforeEach(async ({ page }) => {
  fixture("reset-case");
  await page.route("**/*", route =>
    new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-27: mileage view shows the current month, partial data and recovers from a read error", async ({ page }) => {
  let failNext = true;
  const queries: URLSearchParams[] = [];
  await page.route("**/api/v1/trips/mileage?*", async route => {
    queries.push(new URL(route.request().url()).searchParams);
    if (failNext) {
      failNext = false;
      await route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE", message: "x" } } });
      return;
    }
    await route.fulfill({ json: partial });
  });

  await openMileage(page);
  const { year, month, day } = warsawToday();
  await expect(page.getByRole("button", { name: `Od dnia: 01.${month}.${year}` })).toBeVisible();
  await expect(page.getByRole("button", { name: `Do dnia: ${day}.${month}.${year}` })).toBeVisible();
  await expect(page.getByText("Wybierz pojazd, aby obliczyć kilometry i sprawdzić wpisy.")).toBeVisible();

  await page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true }).click();
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await expect(page.getByRole("alert").filter({ hasText: "Nie można pobrać ewidencji." })).toBeVisible();
  expect(queries[0].get("from_day")).toBe(`${year}-${month}-01`);
  expect(queries[0].get("through")).toBe(`${year}-${month}-${day}`);

  await page.getByRole("button", { name: "Ponów odczyt", exact: true }).click();
  const summary = page.getByRole("region", { name: "Podsumowanie ewidencji" });
  await expect(summary).toBeVisible();
  await expect(summary.locator("dd").nth(0)).toHaveText("2");
  await expect(summary.locator(".mileage-trip-row").last().locator(".mileage-cell")).toContainText(["Brak celu", "Brak kierowcy"]);
  await expect(summary.locator("dt", { hasText: "Brak dystansu" }).locator("+ dd")).toHaveText("1");
  await expect(summary.locator("dt", { hasText: "Suma znanych kilometrów" }).locator("+ dd")).toHaveText("12,5 km");
  await expect(summary.getByText(/Raporty według daty zakończenia przejazdu: 1 z 27 dni/)).toBeVisible();

  // Change the actual period, rather than only asserting the default labels.
  await page.getByRole("button", { name: /^Od dnia:/ }).click();
  const calendar = page.getByRole("dialog", { name: /Wybierz datę: Od dnia/ });
  await calendar.locator(".flatpickr-prev-month").click();
  await calendar.locator(".flatpickr-day:not(.prevMonthDay):not(.nextMonthDay)").first().click();
  const previousMonth = Number(month) === 1 ? 12 : Number(month) - 1;
  const previousYear = Number(month) === 1 ? Number(year) - 1 : Number(year);
  const previousMonthText = String(previousMonth).padStart(2, "0");
  await expect(page.getByRole("button", { name: `Od dnia: 01.${previousMonthText}.${previousYear}` })).toBeVisible();
  await expect.poll(() => queries.at(-1)?.get("from_day")).toBe(`${previousYear}-${previousMonthText}-01`);
  expect(queries.at(-1)?.get("through")).toBe(`${year}-${month}-${day}`);
  await expect(summary.locator(".mileage-trip-row").last().locator(".mileage-cell")).toContainText(["Brak celu", "Brak kierowcy"]);

  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))).toEqual([]);
});

test("SCRUM-27: an invalid range during a slow read clears the loading status", async ({ page }) => {
  let release: () => void = () => {};
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/v1/trips/mileage?*", async route => {
    await gate;
    await route.fulfill({ json: partial }).catch(() => {});
  });
  await openMileage(page);
  await page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true }).click();
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await expect(page.getByRole("status").filter({ hasText: "Pobieranie ewidencji" })).toBeVisible();

  // While the read is pending, move the start date more than 93 days back.
  await page.getByRole("button", { name: /^Od dnia:/ }).click();
  const calendar = page.getByRole("dialog", { name: /Wybierz datę: Od dnia/ });
  for (let month = 0; month < 4; month += 1) await calendar.locator(".flatpickr-prev-month").click();
  await calendar.locator(".flatpickr-day:not(.prevMonthDay):not(.nextMonthDay)").first().click();

  await expect(page.getByRole("alert").filter({ hasText: /najwyżej 93 dni/ })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "Pobieranie ewidencji" })).toHaveCount(0);
  release();
  // The aborted response must not bring back stale results for the invalid range.
  await page.waitForTimeout(300);
  await expect(page.getByRole("region", { name: "Podsumowanie ewidencji" })).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Pobieranie ewidencji" })).toHaveCount(0);
});

test("SCRUM-186: missing report coverage stays unknown and the vehicle picker works by keyboard", async ({ page }) => {
  await page.route("**/api/v1/trips/mileage?*", route => route.fulfill({ json: {
    ...partial, items: [], total: 0,
    summary: { known_km: null, missing_purpose: 0, missing_distance: 0 },
    coverage: { ...partial.coverage, state: "unavailable", covered_days: [], last_success_at: null },
  } }));
  await openMileage(page);
  const picker = page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true });
  await picker.focus();
  await picker.press("Enter");
  await expect(page.getByRole("radio", { name: /Pojazd E2E/ })).toBeVisible();
  await picker.press("Escape");
  await expect(picker).toBeFocused();
  await expect(page.getByRole("radio", { name: /Pojazd E2E/ })).toBeHidden();
  await picker.press("Enter");
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  const summary = page.getByRole("region", { name: "Podsumowanie ewidencji" });
  await expect(summary.locator("dt", { hasText: "Przejazdy w okresie" }).locator("+ dd")).toHaveText("—");
  await expect(summary.locator("dt", { hasText: "Suma znanych kilometrów" }).locator("+ dd")).toHaveText("Brak danych");
  await expect(summary.getByRole("heading", { name: "Historia nie jest jeszcze kompletna" })).toBeVisible();
  await expect(summary.getByText("Brak przejazdów w tym okresie.", { exact: true })).toHaveCount(0);
});

for (const [state, known, total, sum, trips] of [
  ["complete", null, 0, "0 km", "0"],
  ["partial", null, 0, "Brak danych", "—"],
  ["complete", null, 1, "Brak danych", "1"],
  ["complete", 0, 1, "0 km", "1"],
] as const)
test(`SCRUM-27: ${state} coverage, ${total} trips and known distance ${known} show ${sum}`, async ({ page }) => {
  await page.route("**/api/v1/trips/mileage?*", route => route.fulfill({ json: {
    ...partial, items: total ? [partial.items[1]] : [], total,
    summary: { known_km: known, missing_purpose: total, missing_distance: known === null ? total : 0 },
    coverage: { ...partial.coverage, state },
  } }));
  await openMileage(page);
  await page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true }).click();
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  const summary = page.getByRole("region", { name: "Podsumowanie ewidencji" });
  await expect(summary.locator("dt", { hasText: "Przejazdy w okresie" }).locator("+ dd")).toHaveText(trips);
  await expect(summary.locator("dt", { hasText: "Suma znanych kilometrów" }).locator("+ dd")).toHaveText(sum);
});

async function openPeriod(page: Page, login = "e2e-editor") {
  await openMileage(page, login);
  await page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true }).click();
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
}

test("SCRUM-226: edit each cell in place, protect a draft and cancel by keyboard", async ({ page }) => {
  await page.route("**/api/v1/trips/mileage?*", route => route.fulfill({ json: partial }));
  await openPeriod(page);
  const rows = page.locator(".mileage-trip-row");
  const row = rows.first();
  const description = row.getByRole("button", { name: /^Edytuj: Opis/ });
  await expect(description).toBeVisible();
  const width = await row.evaluate(element => element.clientWidth);
  await description.press("Enter");
  const input = row.getByRole("textbox", { name: /Opis przejazdu/ });
  await expect(input).toBeFocused();
  await input.fill("Opis roboczy");
  expect(await row.evaluate(element => element.clientWidth)).toBe(width);
  await expect(rows.last().getByRole("button", { name: /^Edytuj: Cel/ })).toBeDisabled();
  await expect(page.getByRole("tab", { name: /Miesiąc/ })).toBeDisabled();
  await input.press("Escape");
  await expect(row.getByRole("form")).toHaveCount(0);
  await expect(description).toContainText("Dodaj opis");
  await rows.last().getByRole("button", { name: /^Edytuj: Kierowca/ }).click();
  const search = rows.last().getByRole("searchbox");
  await expect(search).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await search.press("Escape");
  await expect(search).toBeHidden();
  await rows.last().getByRole("button", { name: "Zamknij", exact: true }).click();
  await row.getByRole("button", { name: /^Edytuj: Cel/ }).click();
  await expect(row.getByRole("textbox", { name: /Cel przejazdu/ })).toBeFocused();
  await expect(row.getByRole("textbox", { name: /Cel przejazdu/ })).toHaveValue("Dostawa");
});

test("SCRUM-226: viewer reads all three cells without edit actions", async ({ page }) => {
  const item = {
    ...partial.items[0],
    annotation: {
      ...partial.items[0].annotation,
      description: "Dokumenty do podpisu",
      driver: { id: "d1", display_name: "Kierowca testowy" },
    },
  };
  await page.route("**/api/v1/trips/mileage?*", route =>
    route.fulfill({ json: { ...partial, items: [item], total: 1 } }));
  await openPeriod(page, "e2e-viewer");
  const row = page.locator(".mileage-trip-row");
  await expect(row.locator(".mileage-cell-value")).toHaveText(["Dostawa", "Dokumenty do podpisu", "Kierowca testowy"]);
  await expect(row.getByRole("button")).toHaveCount(0);
  await expect(row.getByRole("form")).toHaveCount(0);
});

test("SCRUM-226: a version conflict retains the draft and cancel reloads the row", async ({ page }) => {
  let current = partial.items[0];
  await page.route("**/api/v1/trips/mileage?*", route =>
    route.fulfill({ json: { ...partial, items: [current], total: 1 } }));
  await page.route("**/api/v1/trips/*/annotation", route => {
    current = { ...current, annotation: { ...current.annotation, version: 3, purpose: "Nowszy cel" } };
    return route.fulfill({ status: 409, json: { error: { code: "VERSION_CONFLICT" } } });
  });
  await openPeriod(page);
  const row = page.locator(".mileage-trip-row");
  await row.getByRole("button", { name: /^Edytuj: Cel/ }).click();
  const field = row.getByRole("textbox", { name: /Cel przejazdu/ });
  await field.fill("Mój szkic");
  await row.getByRole("button", { name: "Zapisz zmiany" }).click();
  await expect(row.getByRole("alert")).toContainText("Ktoś zmienił");
  await expect(field).toHaveValue("Mój szkic");
  await row.getByRole("button", { name: "Anuluj zmiany" }).click();
  await expect(row.getByRole("button", { name: /Nowszy cel/ })).toBeVisible();
  await expect(row.getByRole("status")).toHaveCount(0);
});

test("SCRUM-226: save a driver and description without changing the trip purpose", async ({ page }) => {
  const driver = { id: "dddddddd-0000-4000-8000-000000000003", display_name: "Kierowca testowy" };
  await page.route("**/api/v1/trips/mileage?*", route => route.fulfill({ json: partial }));
  await page.route("**/api/v1/drivers/search", route =>
    route.fulfill({ json: { items: [driver], total: 1, page: 1, page_size: 10 } }));
  await page.route("**/api/v1/trips/*/annotation", route =>
    route.fulfill({ json: { ...route.request().postDataJSON(), version: 3, driver } }));
  await openPeriod(page);
  const row = page.locator(".mileage-trip-row").first();
  await row.getByRole("button", { name: /^Edytuj: Kierowca/ }).click();
  await row.getByRole("radio", { name: driver.display_name }).check();
  await row.getByRole("textbox", { name: /Opis przejazdu/ }).fill("Odbiór dokumentów");
  const request = page.waitForRequest(req => req.method() === "PATCH" && req.url().endsWith("/annotation"));
  await row.getByRole("button", { name: "Zapisz zmiany" }).click();
  expect((await request).postDataJSON()).toEqual({
    driver_id: driver.id, description: "Odbiór dokumentów", purpose: "Dostawa", version: 2,
  });
  await expect(row.locator(".mileage-cell-value")).toHaveText(["Dostawa", "Odbiór dokumentów", driver.display_name]);
  await expect(row.getByRole("status")).toHaveText("Zapisano zmiany");
});
