import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

// SCRUM-72: shared order of one vehicle-month and continuity warnings, on the real API.
// Synthetic data only.

const VEHICLE = "11111111-1111-4111-8111-111111111111";

function fixture(command: string) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", command], {
    cwd: "../backend",
    env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
    stdio: "pipe",
  });
}

const warsawDay = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Warsaw" }).format(new Date());

async function openMonthOfVehicle(page: Page) {
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("navigation", { name: "Sekcje aplikacji" })
    .getByRole("link", { name: "Ewidencja przebiegu", exact: true }).click();
  await page.getByRole("tab", { name: "Miesiąc (wszystkie pojazdy)", exact: true }).click();
}

async function chooseVehicle(page: Page) {
  await page.getByRole("button", { name: /^Pojazd \(opcjonalnie\):/ }).click();
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
}

async function addManual(page: Page, start: string, end: string, from: string, to: string) {
  const response = await page.request.post("/api/v1/trips/manual", {
    headers: { Origin: new URL(page.url()).origin },
    data: { vehicle_id: VEHICLE, day: warsawDay(), start_time: start, end_time: end, start_label: from, end_label: to },
  });
  expect(response.status()).toBe(201);
  return (await response.json()).id as string;
}

test.beforeEach(async ({ page }) => {
  fixture("reset-case");
  await page.route("**/*", route =>
    new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-72: the order is saved per vehicle-month, survives reload and shows continuity", async ({ page }, info) => {
  await openMonthOfVehicle(page);
  await addManual(page, "07:00", "07:30", "Baza testowa", "Klient testowy");
  await addManual(page, "08:00", "08:30", "klient  testowy", "Magazyn testowy");
  const list = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" });
  // Without one vehicle the order cannot be changed, and the list says why.
  await expect(page.getByText("Wybierz pojazd, aby ustawić kolejność jego tras.")).toBeVisible();
  await expect(list.getByRole("button", { name: /^Przenieś wyżej/ })).toHaveCount(0);

  await chooseVehicle(page);
  const rows = list.getByRole("listitem");
  const routeOf = (index: number) => rows.nth(index).locator(".mileage-trip-route strong").first();
  await expect(routeOf(0)).toHaveText("Baza testowa");
  await expect(routeOf(1)).toHaveText("klient  testowy");
  // Places that differ only in case and spacing continue the chain.
  await expect(rows.nth(1)).not.toContainText("Niespójność");
  // The seeded WEBFLEET trip has no places: unknown, not a warning.
  await expect(rows.filter({ hasText: "12,5 km" })).toContainText("Ciągłość do sprawdzenia");

  // Keyboard alternative: the second entry moves up.
  await rows.nth(1).getByRole("button", { name: /^Przenieś wyżej/ }).click();
  await expect(page.getByText("Zmieniono kolejność tras.")).toBeVisible();
  await expect(routeOf(0)).toHaveText("klient  testowy");
  await expect(rows.nth(1)).toContainText("Niespójność z poprzednią trasą");
  await expect(rows.nth(1)).toContainText("Kolejność niezgodna z czasem");

  // The order is read back from the server after the view is rebuilt and the sort changes.
  await page.getByRole("tab", { name: "Okres pojazdu", exact: true }).click();
  await page.getByRole("tab", { name: "Miesiąc (wszystkie pojazdy)", exact: true }).click();
  await chooseVehicle(page);
  await expect(routeOf(0)).toHaveText("klient  testowy");
  await page.getByRole("combobox", { name: /^Sortowanie/ }).selectOption("newest");
  await expect(page.getByText("Zmiana kolejności działa w sortowaniu „Kolejność”.")).toBeVisible();
  await page.getByRole("combobox", { name: /^Sortowanie/ }).selectOption("order");
  await expect(routeOf(0)).toHaveText("klient  testowy");

  if (info.project.name === "desktop") {
    // Drag and drop: the WEBFLEET trip goes to the top.
    const seeded = rows.filter({ hasText: "12,5 km" });
    await seeded.dragTo(rows.nth(0), { targetPosition: { x: 40, y: 4 } });
    await expect(page.getByText("Zmieniono kolejność tras.")).toBeVisible();
    await expect(rows.nth(0)).toContainText("12,5 km");
  }

  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))).toEqual([]);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("SCRUM-72: a parallel change of the order is reported, not overwritten", async ({ page }) => {
  await openMonthOfVehicle(page);
  const first = await addManual(page, "06:00", "06:20", "A testowe", "B testowe");
  await addManual(page, "06:30", "06:50", "B testowe", "C testowe");
  await chooseVehicle(page);
  const rows = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" }).getByRole("listitem");
  await expect(rows.nth(0)).toContainText("A testowe");
  // Someone else moves the first entry down in the meantime.
  const other = await page.request.post("/api/v1/trips/ledger/order", {
    headers: { Origin: new URL(page.url()).origin },
    data: { vehicle_id: VEHICLE, month: warsawDay().slice(0, 7), version: 0, trip_id: first, step: 1 },
  });
  expect(other.status()).toBe(200);
  // This page still holds version 0: the move is refused and the list refreshed.
  await rows.nth(1).getByRole("button", { name: /^Przenieś wyżej/ }).click();
  await expect(page.getByText(/Kolejność zmienił w międzyczasie ktoś inny/)).toBeVisible();
  await expect(rows.nth(0)).toContainText("B testowe");
  await expect(rows.nth(1)).toContainText("A testowe");
});

test("SCRUM-72: a single search hit keeps both directions; a missing start time is not midnight", async ({ page }) => {
  await openMonthOfVehicle(page);
  await addManual(page, "05:00", "05:10", "Start alfa", "Koniec alfa");
  await addManual(page, "05:20", "05:30", "Start beta", "Koniec beta");
  await addManual(page, "05:40", "05:50", "Start gamma", "Koniec gamma");
  const untimed = await page.request.post("/api/v1/trips/manual", {
    headers: { Origin: new URL(page.url()).origin },
    data: { vehicle_id: VEHICLE, day: warsawDay(), end_time: "11:00", start_label: "Koniec beta", end_label: "Bez godziny cel" },
  });
  expect(untimed.status()).toBe(201);
  await chooseVehicle(page);
  const list = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" });
  const rows = list.getByRole("listitem");
  const unknownTime = rows.filter({ hasText: "→ Bez godziny cel" });
  await expect(unknownTime).toContainText("brak godziny");

  // Only "beta" is listed, yet it sits in the middle of the month: both moves stay possible.
  await page.getByLabel("Szukaj", { exact: true }).fill("Start beta");
  await expect(rows).toHaveCount(1);
  const beta = rows.first();
  await expect(beta.getByRole("button", { name: /^Przenieś wyżej/ })).toBeEnabled();
  await expect(beta.getByRole("button", { name: /^Przenieś niżej/ })).toBeEnabled();
  await beta.getByRole("button", { name: /^Przenieś wyżej/ }).click();
  await expect(page.getByText("Zmieniono kolejność tras.")).toBeVisible();
  await page.getByLabel("Szukaj", { exact: true }).fill("");
  const order = rows.locator(".mileage-trip-route strong:first-child");
  await expect(order.filter({ hasText: /^Start (alfa|beta|gamma)$/ })).toHaveText(["Start beta", "Start alfa", "Start gamma"]);

  // The untimed entry placed after a timed one: "to check", never a red time conflict.
  const untimedRow = rows.filter({ hasText: "→ Bez godziny cel" });
  await page.getByRole("button", { name: /^Przenieś niżej: .*Koniec beta$/ }).click();
  await expect(page.getByText("Zmieniono kolejność tras.")).toBeVisible();
  // Same place as the end of "beta" and no start time: to check, never a red conflict.
  await expect(untimedRow).toContainText("Ciągłość do sprawdzenia");
  await expect(untimedRow).toContainText("Brak godziny rozpoczęcia");
  await expect(untimedRow).not.toContainText("Niespójność");
});

test("SCRUM-72: a viewer sees continuity but no move controls", async ({ page }) => {
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill("e2e-viewer");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("navigation", { name: "Sekcje aplikacji" })
    .getByRole("link", { name: "Ewidencja przebiegu", exact: true }).click();
  await page.getByRole("tab", { name: "Miesiąc (wszystkie pojazdy)", exact: true }).click();
  await chooseVehicle(page);
  const list = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" });
  await expect(list.getByRole("listitem").first()).toBeVisible();
  await expect(list.getByRole("button", { name: /^Przenieś/ })).toHaveCount(0);
  await expect(page.locator(".ledger-order-hint")).toHaveCount(0);
});
