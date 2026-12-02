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

async function openMileage(page: Page) {
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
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
  await expect(summary.getByRole("list", { name: "Przejazdy w ewidencji" })).toContainText("Brak celu · Brak kierowcy");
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
  await expect(summary.getByRole("list", { name: "Przejazdy w ewidencji" })).toContainText("Brak celu · Brak kierowcy");

  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))).toEqual([]);
  // The other planned modules must stay placeholders.
  for (const title of ["Serwis", "Karty paliwowe"]) {
    const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
    if (await menu.isVisible()) await menu.click();
    const link = page.getByRole("navigation", { name: "Sekcje aplikacji" })
      .getByRole("link", { name: `${title} Planowane`, exact: true });
    await link.focus();
    await expect(link).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator(".planned-page").getByText("Planowane", { exact: true })).toBeVisible();
  }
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
