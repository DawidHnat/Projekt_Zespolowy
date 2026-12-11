import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Page, type Route } from "@playwright/test";

// SCRUM-68/70/85/88 (etap 05): tile entry, driver picker, length reason and history entry.
// Synthetic data only; lists and errors are mocked on top of the E2E backend.

const vehicleName = "Pojazd E2E";
const drivers = Array.from({ length: 12 }, (_, index) => ({
  id: `dddddddd-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
  display_name: `Kierowca ${String(index + 1).padStart(2, "0")}`,
  first_name: "Kierowca", last_name: String(index + 1), identifier: `K-${index + 1}`,
  phone: null, email: null, active: true, version: 1, needs_completion: false, categories: ["B"],
  categories_version: "pl-2026-11-27", vehicles_total: 0, first_vehicle: null,
  compatibility: { status: "unverified", reason: "no_active_assignments", reasons: [], incompatible_count: 0, unverified_count: 0, message: "" },
}));

async function login(page: Page, hash: string) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(`/${hash}`);
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
}

async function mockDriverSearch(page: Page, failFirst: boolean) {
  let fail = failFirst;
  const bodies: Record<string, unknown>[] = [];
  await page.route("**/api/v1/drivers/search", (route: Route) => {
    const body = route.request().postDataJSON();
    bodies.push(body);
    if (fail) { fail = false; return route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE" } } }); }
    const q = String(body.q ?? "").toLowerCase();
    const matching = drivers.filter(person => person.display_name.toLowerCase().includes(q));
    const start = (body.page - 1) * body.page_size;
    return route.fulfill({ json: { items: matching.slice(start, start + body.page_size), total: matching.length, page: body.page, page_size: body.page_size } });
  });
  return bodies;
}

test.beforeEach(() => {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
});

test("etap05: the tile opens the full profile by pointer and keyboard, other actions stay separate", async ({ page }) => {
  await login(page, "#vehicles");
  const tile = page.getByRole("article", { name: `Kafelek ${vehicleName}`, exact: true });
  const dialog = page.getByRole("dialog", { name: vehicleName });
  await tile.locator("dl").click();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  const open = tile.getByRole("button", { name: vehicleName, exact: true });
  await expect(open).toBeFocused();
  await open.press("Enter");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await tile.getByRole("button", { name: `Zdjęcie: ${vehicleName}`, exact: true }).click();
  await expect(dialog.getByRole("button", { name: "Zamknij zdjęcie pojazdu", exact: true })).toBeVisible();
  await expect(dialog.getByRole("tab")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  await tile.getByRole("link", { name: "Na mapie" }).click();
  await expect(page).toHaveURL(/#map$/);
  await expect(dialog).toBeHidden();
});

test("etap05: missing vehicle length is explained in the licence requirement", async ({ page }) => {
  await page.route("**/api/v1/fleet/vehicles/*", async route => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const vehicle = await response.json();
    await route.fulfill({ response, json: { ...vehicle, vehicle_type: "autobus", passenger_seats: 12, vehicle_length_m: null,
      license_requirement: { status: "unverified", required_category: null, accepted_categories: [], reason: "missing_vehicle_length", source: "missing" } } });
  });
  await login(page, "#vehicles");
  await page.getByRole("button", { name: `Szczegóły: ${vehicleName}`, exact: true }).click();
  await expect(page.getByRole("dialog", { name: vehicleName })).toContainText("Niezweryfikowane (brak długości");
});

test("etap05: the trip driver picker searches pages, retries and keeps a historical driver", async ({ page }) => {
  const historical = { id: "dddddddd-0000-4000-8000-0000000000aa", display_name: "Anna Historyczna", historical_warning: "Dane historyczne." };
  const patches: Record<string, unknown>[] = [];
  await page.route("**/api/v1/trips/*/annotation", route => {
    const body = route.request().postDataJSON();
    patches.push(body);
    const driver = "driver_id" in body ? drivers.find(person => person.id === body.driver_id) : null;
    return route.fulfill({ json: {
      purpose: body.purpose, description: body.description, version: body.version + 1,
      driver_id: "driver_id" in body ? body.driver_id : historical.id,
      driver: "driver_id" in body ? (driver ? { id: driver.id, display_name: driver.display_name } : null) : historical,
      updated_at: "2026-12-02T10:00:00Z", updated_by: { id: "u", display_name: "Edytor" },
    } });
  });
  await page.route(/\/api\/v1\/trips\?/, async route => {
    const vehicles = await (await page.request.get("/api/v1/fleet/vehicles?page_size=1")).json();
    const start = new Date(Date.now() - 2 * 3600_000).toISOString();
    await route.fulfill({ json: { total: 1, page: 1, page_size: 10, coverage: null, items: [{
      id: "eeeeeeee-0000-4000-8000-000000000001", vehicle_id: vehicles.items[0]?.id ?? "v", vehicle_name: vehicleName,
      start_at: start, end_at: new Date(Date.now() - 3600_000).toISOString(), distance_km: 12.5, duration_seconds: 3600,
      geometry: null, start_address: null, end_address: null, driver_id: null, withdrawn_at: null,
      annotation: { purpose: "", description: "", driver_id: historical.id, driver: historical, version: 1, updated_at: null, updated_by: null },
    }] } });
  });
  const searches = await mockDriverSearch(page, true);
  await login(page, "#vehicles");
  await page.getByRole("button", { name: `Szczegóły: ${vehicleName}`, exact: true }).click();
  const dialog = page.getByRole("dialog", { name: vehicleName });
  await dialog.getByRole("tab", { name: "Podróże", exact: true }).click();
  await dialog.getByRole("list", { name: "Przejazdy pojazdu", exact: true }).getByRole("button").first().click();
  const form = dialog.getByRole("form", { name: "Cel i opis przejazdu", exact: true });
  const picker = form.getByRole("button", { name: /^Kierowca w ewidencji/ });
  await expect(picker).toHaveAccessibleName(/Anna Historyczna/);

  await form.getByLabel(/Cel przejazdu/).fill("Serwis");
  await form.getByRole("button", { name: "Zapisz cel i opis", exact: true }).click();
  await expect.poll(() => patches.length).toBe(1);
  expect(patches[0]).not.toHaveProperty("driver_id");

  await picker.click();
  await expect(form.getByRole("alert")).toContainText("Nie można pobrać kierowców.");
  await form.getByRole("button", { name: "Ponów listę kierowców", exact: true }).click();
  await expect(form.getByRole("radio", { name: /Kierowca 01/ })).toBeVisible();
  await expect(form.getByRole("radio", { name: /Anna Historyczna · obecny wybór/ })).toBeChecked();
  await form.getByRole("button", { name: /Następna strona|Następna/ }).first().click();
  await form.getByRole("radio", { name: /Kierowca 11/ }).check();
  await expect(picker).toBeFocused();
  await expect(picker).toHaveAccessibleName(/Kierowca 11/);
  await form.getByRole("button", { name: "Zapisz cel i opis", exact: true }).click();
  await expect.poll(() => patches.length).toBe(2);
  expect(patches[1].driver_id).toBe(drivers[10].id);
  expect(searches.every(body => body.active === true && Number(body.page_size) <= 100)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const result = await new AxeBuilder({ page }).include("dialog[open]").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))).toEqual([]);
});

test("etap05: a restored vehicle inactive in the source opens from the assignment history", async ({ page }) => {
  const driver = drivers[0];
  await page.route("**/api/v1/drivers/search", route => route.fulfill({ json: { items: [driver], total: 1, page: 1, page_size: 25,
    summary: { total: 1, active: 1, active_unassigned: 1, active_missing_categories: 0, assignments_to_check: { status: "evaluated", total: 0 }, scope: "current_source_and_filters" } } }));
  await page.route(`**/api/v1/drivers/${driver.id}`, route => route.fulfill({ json: driver }));
  await page.route(`**/api/v1/drivers/${driver.id}/assignments*`, async route => {
    const vehicles = await (await page.request.get("/api/v1/fleet/vehicles?page_size=1")).json();
    const vehicle = vehicles.items[0];
    return route.fulfill({ json: { total: 1, page: 1, page_size: 10, items: [{
      id: "aaaaaaaa-0000-4000-8000-000000000001", driver_id: driver.id, active: false, start_known: true,
      started_at: "2026-10-01T08:00:00Z", ended_at: "2026-11-01T08:00:00Z", recorded_at: "2026-10-01T08:00:00Z",
      vehicle: { id: vehicle.id, name: vehicle.name, license_plate: vehicle.license_plate, active: false, archived: false },
      compatibility: null,
    }] } });
  });
  await login(page, "#drivers");
  await page.getByRole("button", { name: driver.display_name, exact: true }).first().click();
  const profile = page.getByRole("dialog", { name: driver.display_name, exact: true });
  await profile.getByRole("tab", { name: /Pojazdy/ }).click();
  await profile.getByRole("button", { name: "Historia", exact: true }).click();
  const details = page.getByRole("button", { name: "Szczegóły pojazdu", exact: true });
  await expect(details).toBeEnabled();
  await details.click();
  await expect(page.getByRole("dialog", { name: vehicleName })).toBeVisible();
});
