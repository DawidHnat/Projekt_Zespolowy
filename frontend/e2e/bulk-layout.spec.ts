import { execFileSync } from "node:child_process";
import { test, expect, type Page, type Request } from "@playwright/test";
import type { Vehicle, VehicleList, FleetMap } from "../src/features/fleet/model/types";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const name = (n: number) => `Pojazd E2E ${String(n).padStart(2, "0")}`;
const card = (page: Page, n: number) => page.getByRole("article", { name: `Kafelek ${name(n)}`, exact: true });
async function options(page: Page) {
  await page.getByRole("button", { name: "Opcje kafelków", exact: true }).click();
  return page.getByRole("dialog", { name: "Opcje kafelków", exact: true });
}
const sizePicker = (page: Page) => ({ selectOption: async (value: string) => {
  const dialog = await options(page);
  await dialog.getByRole("combobox", { name: "Rozmiar kafelków", exact: true }).selectOption(value);
  if (value !== "custom") await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
} });
async function allVehicles(page: Page) {
  const dialog = await options(page);
  const scope = dialog.getByRole("button", { name: "Wszystkie pojazdy", exact: true });
  await scope.click();
  await expect(scope).toHaveAttribute("aria-pressed", "true");
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
}
async function selectedTwo(page: Page) {
  const dialog = await options(page);
  await expect(dialog.getByRole("button", { name: "Zaznaczone 2", exact: true })).toHaveAttribute("aria-pressed", "true");
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
}
const pageSize = (page: Page) => page.getByRole("combobox", { name: "Elementów na stronę: pojazdy", exact: true });
const next = (page: Page) => page.getByRole("button", { name: "Następna strona: pojazdy", exact: true });
const previous = (page: Page) => page.getByRole("button", { name: "Poprzednia strona: pojazdy", exact: true });
const range = (page: Page) => page.getByRole("navigation", { name: "Strony: pojazdy", exact: true }).locator(".list-range");
const search = (page: Page) => page.getByRole("searchbox", { name: "Szukaj pojazdu", exact: true });
const storedWidth = async (page: Page, n: number, width: number) =>
  expect.poll(() => card(page, n).evaluate(element => element.style.width)).toBe(`${width}px`);

async function savedPreferences(page: Page) {
  const response = await page.request.get("/api/v1/preferences/vehicles");
  expect(response.ok()).toBeTruthy();
  return (await response.json()).value;
}

async function login(page: Page, role = "editor") {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Pojazdy\.?$/ })).toBeVisible();
}

async function logout(page: Page) {
  const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("button", { name: "Wyloguj się", exact: true }).click();
  await expect(page.getByRole("button", { name: "Zaloguj się", exact: true })).toBeVisible();
}

async function fleet(page: Page, legacy = false) {
  await login(page);
  const list: VehicleList = await (await page.request.get("/api/v1/fleet/vehicles")).json();
  const map: FleetMap = await (await page.request.get("/api/v1/fleet/map")).json();
  const user = (await (await page.request.get("/api/v1/auth/me")).json()).user;
  const vehicles: Vehicle[] = [];
  const add = () => {
    const n = vehicles.length + 1;
    vehicles.push({ ...list.items[0], id: id(n), name: name(n), license_plate: `SYN ${n}` });
  };
  for (let n = 0; n < 26; n++) add();
  const filtered = (url: string) => {
    const params = new URL(url).searchParams;
    const q = (params.get("q") ?? "").toLocaleLowerCase("pl");
    const status = params.get("status");
    return vehicles.filter(v => (!status || v.status === status) && `${v.name} ${v.license_plate}`.toLocaleLowerCase("pl").includes(q));
  };
  await page.route(/\/api\/v1\/fleet\/vehicles\?/, route => {
    const params = new URL(route.request().url()).searchParams;
    const items = filtered(route.request().url());
    const page = Number(params.get("page") ?? 1);
    const page_size = Number(params.get("page_size") ?? 25);
    return route.fulfill({ json: { ...list, page, page_size, total: items.length, items: items.slice((page - 1) * page_size, page * page_size) } });
  });
  const mapRequests: URL[] = [];
  await page.route(/\/api\/v1\/fleet\/map(?:\?|$)/, route => {
    const url = route.request().url();
    mapRequests.push(new URL(url));
    const items = filtered(url);
    return route.fulfill({ json: { ...map, total: items.length, located: items.length,
      features: items.map(v => ({ ...map.features[0], properties: { ...map.features[0].properties, id: v.id, name: v.name } })) } });
  });
  const key = `fleet-flow.vehicles.v2.${user.id}`;
  if (legacy) await page.evaluate(({ userId, first, second }) => {
    localStorage.removeItem(`fleet-flow.vehicles.v2.${userId}`);
    localStorage.setItem(`fleet-flow.vehicles.v1.${userId}`, JSON.stringify({
      [first]: { width: 400, height: 500 }, [second]: { width: 320, height: 600 },
    }));
  }, { userId: user.id, first: id(1), second: id(11) });
  await page.reload();
  if (legacy) {
    await page.goto("/#settings");
    await page.getByRole("button", { name: /Układ i moduły/ }).click();
    await page.getByRole("button", { name: "Importuj ustawienia pojazdów", exact: true }).click();
    await expect.poll(async () => (await savedPreferences(page))?.layout?.sizes?.[id(1)]).toEqual({ width: 400, height: 500 });
    await page.goto("/#vehicles");
  }
  await expect(card(page, 1)).toBeVisible();
  await expect(search(page)).toBeEnabled();
  return { key, add, mapRequests, vehicles };
}

test.beforeEach(async ({ page }) => {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-46: selection spans pages and filters, one-axis edits preserve heights and migration keeps photos", async ({ page }) => {
  const { vehicles } = await fleet(page, true);
  await expect(card(page, 1)).toHaveCSS("height", "500px");
  // Synthetic vehicles exist only in the mocked list, so their shared photo API is mocked too.
  let photoVersion = 0;
  // A fixed valid 1x1 PNG stands in for the stored photo of the synthetic vehicle.
  const photoBody = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPQyVsBAAIMAUNPmq6sAAAAAElFTkSuQmCC", "base64");
  await page.route(/\/api\/v1\/fleet\/vehicles\/[^/]+\/(photo|photo\/content|documents)(\?.*)?$/, async route => {
    const url = new URL(route.request().url());
    const state = { available: photoVersion > 0, version: photoVersion, status: photoVersion ? "clean" : "none", code: null,
      mime_type: photoVersion ? "image/webp" : null, size_bytes: null, width_px: null, height_px: null, updated_at: null };
    if (url.pathname.endsWith("/photo/content"))
      return photoVersion ? route.fulfill({ contentType: "image/png", body: photoBody }) : route.fulfill({ status: 404, json: { error: { code: "NOT_FOUND" } } });
    if (url.pathname.endsWith("/documents"))
      return route.fulfill({ json: { vehicle_id: id(1), card_version: 1, inspection_due_on: null, insurance_due_on: null,
        limits: { max_file_bytes: 10485760, max_files_per_kind: 3, photo_max_edge_px: 1024 }, photo: state, items: [] } });
    if (route.request().method() === "PUT") {
      photoVersion += 1;
      // The mocked list reports the new shared photo version, like the real API.
      vehicles[0].photo_version = photoVersion;
      return route.fulfill({ json: { ...state, available: true, version: photoVersion, status: "clean" } });
    }
    return route.fallback();
  });
  await card(page, 1).getByRole("button", { name: `Zdjęcie: ${name(1)}`, exact: true }).click();
  const png = await page.evaluate(() => {
    const canvas = document.createElement("canvas"); canvas.width = 8; canvas.height = 8;
    canvas.getContext("2d")!.fillRect(0, 0, 8, 8);
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await page.getByRole("dialog").getByLabel("Zdjęcie pojazdu", { exact: true }).setInputFiles({ name: "synthetic-migration.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
  await expect(page.getByRole("dialog").getByRole("button", { name: "Usuń zdjęcie", exact: true })).toBeEnabled();
  await page.getByRole("dialog").getByRole("button", { name: "Gotowe", exact: true }).click();
  await pageSize(page).selectOption("10");
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  await card(page, 1).getByRole("checkbox").press("Space");
  await next(page).click();
  await expect(card(page, 11)).toBeVisible();
  await card(page, 11).getByRole("heading", { name: name(11), exact: true }).click();
  await selectedTwo(page);
  await sizePicker(page).selectOption("custom");
  const dialog = page.getByRole("dialog");
  const width = dialog.getByRole("slider", { name: "Szerokość kafelka", exact: true });
  await width.press("Home");
  for (let n = 0; n < 12; n++) await width.press("ArrowRight");
  await page.screenshot({ path: test.info().outputPath("bulk-mixed-sizes.png") });
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  await storedWidth(page, 11, 400);
  await expect(card(page, 11)).toHaveCSS("height", "600px");
  await previous(page).click();
  await expect(card(page, 1)).toHaveCSS("height", "500px");
  await sizePicker(page).selectOption("custom");
  await dialog.getByRole("slider", { name: "Wysokość kafelka", exact: true }).press("End");
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  await expect(card(page, 1)).toHaveCSS("height", "720px");
  await storedWidth(page, 1, 400);
  await next(page).click();
  await expect(card(page, 11)).toHaveCSS("height", "720px");
  await storedWidth(page, 11, 400);
  await search(page).fill(name(26));
  await expect(card(page, 26)).toBeVisible();
  await selectedTwo(page);
  await sizePicker(page).selectOption("Duże");
  await storedWidth(page, 26, 320);
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await expect(page.getByRole("button", { name: "Edytuj układ", exact: true })).toBeVisible();
  // SCRUM-148: the layout lives on the account; the browser no longer keeps a copy.
  const saved = (await savedPreferences(page)).layout;
  expect(saved.version).toBe(2);
  expect(saved.sizes[id(1)]).toEqual({ width: 480, height: 500 });
  expect(saved.sizes[id(11)]).toEqual({ width: 480, height: 500 });
  expect(saved.defaultSize).toEqual({ width: 320, height: 440 });
  await search(page).fill("");
  await expect.poll(async () => (await savedPreferences(page)).filters.q).toBe("");
  await page.reload();
  await storedWidth(page, 1, 480);
  expect(await card(page, 1).evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual((await page.viewportSize())!.width);
  await expect(card(page, 1).getByRole("img", { name: `Zdjęcie: ${name(1)}`, exact: true })).toBeVisible();
});

test("SCRUM-46: all scope includes filtered, unloaded and future vehicles; cancel restores sizes", async ({ page }) => {
  const fixture = await fleet(page);
  await pageSize(page).selectOption("10");
  await search(page).fill(name(1));
  await expect(range(page)).toHaveText("1–1 z 1");
  await expect(card(page, 1)).toBeVisible();
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  await allVehicles(page);
  await sizePicker(page).selectOption("Duże");
  // Use the explicit clear action after the native modal has closed (also on touch).
  await expect(page.getByRole("dialog", { name: "Opcje kafelków", exact: true })).not.toBeVisible();
  await page.getByRole("button", { name: "Wyczyść filtry", exact: true }).click();
  await expect(search(page)).toHaveValue("");
  await expect(range(page)).toHaveText("1–10 z 26");
  await next(page).click();
  await storedWidth(page, 11, 480);
  await page.getByRole("button", { name: "Anuluj", exact: true }).click();
  await expect(card(page, 11)).toHaveCSS("width", "320px");
  // Hold the filter autosave: an enabled edit button must not silently ignore a click.
  let releaseFilterWrite!: () => void;
  const filterWriteGate = new Promise<void>(resolve => { releaseFilterWrite = resolve; });
  const isFilterWrite = (request: import("@playwright/test").Request) =>
    request.method() === "PUT" && request.url().endsWith("/api/v1/preferences/vehicles") &&
    request.postDataJSON().value.filters.q === name(26);
  await page.route("**/api/v1/preferences/vehicles", async route => {
    if (isFilterWrite(route.request())) await filterWriteGate;
    await route.fallback();
  });
  const filterWriteStarted = page.waitForRequest(isFilterWrite);
  const editLayout = page.getByRole("button", { name: "Edytuj układ", exact: true });
  try {
    await search(page).fill(name(26));
    await filterWriteStarted;
    await expect(card(page, 26)).toBeVisible();
    await expect(editLayout).toBeDisabled();
  } finally {
    releaseFilterWrite();
  }
  await editLayout.click();
  await allVehicles(page);
  await sizePicker(page).selectOption("Małe");

  await storedWidth(page, 26, 280);

  let releaseLayoutWrite!: () => void;
  const layoutWriteGate = new Promise<void>(resolve => { releaseLayoutWrite = resolve; });
  const preferencesUrl = "**/api/v1/preferences/vehicles";
  const isLayoutWrite = (request: Request) =>
    request.method() === "PUT" &&
    new URL(request.url()).pathname === "/api/v1/preferences/vehicles" &&
    request.postDataJSON().value.layout.defaultSize.width === 280;
  await page.route(preferencesUrl, async route => {
    if (isLayoutWrite(route.request())) await layoutWriteGate;
    await route.fallback();
  });
  try {
    await Promise.all([
      page.waitForRequest(isLayoutWrite, { timeout: 10_000 }),
      page.getByRole("button", { name: "Zapisz układ", exact: true }).click(),
    ]);
    await page.getByRole("button", { name: "Wyczyść filtry", exact: true }).click();
    await expect(search(page)).toHaveValue("");
    await expect(range(page)).toHaveText("1–10 z 26");
  } finally {
    releaseLayoutWrite();
  }

  await expect(page.getByRole("button", { name: "Edytuj układ", exact: true })).toBeVisible();
  await expect.poll(async () => {
    const saved = await savedPreferences(page);
    return { defaultSize: saved?.layout.defaultSize, query: saved?.filters.q };
  }).toEqual({ defaultSize: { width: 280, height: 420 }, query: "" });
  fixture.add();
  await page.reload();
  await expect(search(page)).toHaveValue("");
  await pageSize(page).selectOption("100");
  await expect(page.getByRole("article")).toHaveCount(27);
  await expect(card(page, 27)).toHaveCSS("width", "280px");
  await expect(card(page, 27)).toHaveCSS("height", "420px");
  // SCRUM-148: the layout lives on the account; the browser no longer keeps a copy.
  const saved = (await savedPreferences(page)).layout;
  expect(saved.defaultSize).toEqual({ width: 280, height: 420 });
  expect(saved.sizes).toEqual({});
});

test("SCRUM-46: page size is shared, resets page one, preserves full map data and is account-isolated", async ({ page }) => {
  const fixture = await fleet(page);
  await pageSize(page).selectOption("10");
  await expect(range(page)).toHaveText("1–10 z 26");
  await next(page).click();
  await expect(range(page)).toHaveText("11–20 z 26");
  for (const size of [25, 50, 100]) {
    await pageSize(page).selectOption(String(size));
    await expect(previous(page)).toBeDisabled();
    await expect(range(page)).toHaveText(`1–${Math.min(size, 26)} z 26`);
  }
  await pageSize(page).selectOption("10");
  await page.goto("/#map");
  await expect(page.locator(".vehicle-card")).toHaveCount(10);
  await expect.poll(() => fixture.mapRequests.length).toBeGreaterThan(0);
  await next(page).click();
  await expect(range(page)).toHaveText("11–20 z 26");
  await pageSize(page).selectOption("50");
  await expect(page.locator(".vehicle-card")).toHaveCount(26);
  await page.goto("/#dashboard");
  await expect(pageSize(page)).toHaveValue("50");
  await expect(page.locator("table.vehicle-table tbody tr")).toHaveCount(26);
  await pageSize(page).selectOption("10");
  await expect(page.locator("table.vehicle-table tbody tr")).toHaveCount(10);
  await page.goto("/#vehicles");
  await search(page).fill("no-such-synthetic-vehicle");
  await expect(range(page)).toHaveText("0–0 z 0");
  await expect(next(page)).toBeDisabled();
  await expect(previous(page)).toBeDisabled();
  await search(page).fill(name(26));
  await expect(range(page)).toHaveText("1–1 z 1");
  await expect(next(page)).toBeDisabled();
  await expect(previous(page)).toBeDisabled();
  await search(page).fill("");
  await pageSize(page).selectOption("100");
  await expect.poll(async () => (await savedPreferences(page))?.pageSize).toBe(100);
  await logout(page);
  await login(page, "viewer");
  await expect(pageSize(page)).toHaveValue("25");
  await logout(page);
  await login(page);
  await expect(pageSize(page)).toHaveValue("100");
  expect(fixture.mapRequests.length).toBeGreaterThan(0);
  expect(fixture.mapRequests.every(url => !url.searchParams.has("page") && !url.searchParams.has("page_size"))).toBeTruthy();
  await expect(range(page)).toHaveText("1–26 z 26");
  await range(page).scrollIntoViewIfNeeded();
  await page.screenshot({ path: test.info().outputPath("bulk-pagination.png") });
});
