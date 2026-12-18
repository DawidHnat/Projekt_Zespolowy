import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

// SCRUM-57/59/87/88 (etap 07): one vehicle card leads to scans, ended assignments and the
// audit trail, also after archiving. Real local API with the synthetic E2E database and
// scanner; routes only force errors or delays. No product data is added.

const origin = { Origin: "http://127.0.0.1:54173" };

async function login(page: Page, role: "editor" | "viewer", hash = "#vehicles") {
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.goto(`/${hash}`);
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
}

async function png(page: Page) {
  const encoded = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 64;
    canvas.height = 64;
    canvas.getContext("2d")!.fillRect(0, 0, 64, 64);
    return canvas.toDataURL("image/png").split(",")[1];
  });
  return Buffer.from(encoded, "base64");
}

/** Synthetic history through the API: scan, dates, an assignment, then archiving ends it. */
async function archivedCardWithHistory(page: Page) {
  const vehicles = await (await page.request.get("/api/v1/fleet/vehicles?q=Pojazd%20E2E")).json();
  const vehicle = vehicles.items.find((item: { name: string }) => item.name === "Pojazd E2E");
  // reset-case preserves card dates. Establish the same audit baseline for both
  // browser profiles instead of inheriting the desktop run's inspection date.
  const initial = await (await page.request.get(`/api/v1/fleet/vehicles/${vehicle.id}/documents`)).json();
  const cleared = await page.request.patch(`/api/v1/fleet/vehicles/${vehicle.id}/documents/dates`, {
    headers: origin,
    data: { inspection_due_on: null, insurance_due_on: null, card_version: initial.card_version },
  });
  expect(cleared.ok()).toBeTruthy();
  const scan = await page.request.post(`/api/v1/fleet/vehicles/${vehicle.id}/documents`, {
    headers: origin,
    multipart: { kind: "inspection", file: { name: "badanie-syntetyczne.png", mimeType: "image/png", buffer: await png(page) } },
  });
  expect(scan.status()).toBe(201);
  const state = await (await page.request.get(`/api/v1/fleet/vehicles/${vehicle.id}/documents`)).json();
  const dates = await page.request.patch(`/api/v1/fleet/vehicles/${vehicle.id}/documents/dates`, {
    headers: origin, data: { inspection_due_on: "2027-03-31", card_version: state.card_version },
  });
  expect(dates.ok()).toBeTruthy();
  const driverResponse = await page.request.post("/api/v1/drivers", {
    headers: origin, data: { phone: "+48 435 322 245", first_name: "Ewa", last_name: "Historyczna", identifier: "SYN-HIST-07", categories: ["B", "C"] },
  });
  expect(driverResponse.status()).toBe(201);
  const driver = await driverResponse.json();
  const assigned = await page.request.post(`/api/v1/drivers/${driver.id}/assignments`, {
    headers: origin, data: { version: driver.version, vehicle_id: vehicle.id },
  });
  expect(assigned.status()).toBe(201);
  const card = await (await page.request.get(`/api/v1/fleet/vehicles/${vehicle.id}`)).json();
  const archived = await page.request.post(`/api/v1/fleet/vehicles/${vehicle.id}/archive`, {
    headers: origin, data: { card_version: card.card_version, reason: "Syntetyczny test historii" },
  });
  expect(archived.ok()).toBeTruthy();
  return vehicle.id as string;
}

test.beforeEach(() => {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
});

test("etap07: the archived card shows its scan, ended assignment and audit trail; a viewer reads the same", async ({ page, browser }) => {
  await login(page, "editor");
  await expect(page.getByRole("article", { name: "Kafelek Pojazd E2E", exact: true })).toBeVisible();
  await archivedCardWithHistory(page);
  await page.reload();
  await page.getByLabel("Archiwum pojazdów").selectOption("archived");
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Pojazd E2E" });

  await dialog.getByRole("tab", { name: "Przegląd", exact: true }).click();
  await expect(dialog.getByText("Pojazd jest w archiwum. Dokumenty są tylko do odczytu.")).toBeVisible();
  await dialog.locator("summary").filter({ hasText: "Następne badanie" }).click();
  const scans = dialog.getByRole("list", { name: "Skany: Badanie techniczne", exact: true });
  await expect(scans).toContainText("badanie-syntetyczne.png");
  await expect(dialog.getByText("31.03.2027")).toBeVisible();
  const download = page.waitForEvent("download");
  await scans.getByRole("button", { name: "Pobierz: badanie-syntetyczne.png", exact: true }).click();
  expect((await download).suggestedFilename()).toBe("badanie-syntetyczne.png");
  await expect(dialog.getByLabel("Dodaj skan: Badanie techniczne", { exact: true })).toHaveCount(0);

  await dialog.getByRole("tab", { name: "Kierowca", exact: true }).click();
  const assignments = dialog.getByRole("list", { name: "Przypisania kierowców pojazdu", exact: true });
  await expect(assignments).toContainText("Ewa Historyczna");
  await expect(assignments).toContainText("Zakończone");
  await expect(dialog.getByText(/przywrócenie nie wznawia ich automatycznie/)).toBeVisible();
  await dialog.getByLabel("Stan przypisań pojazdu", { exact: true }).selectOption("current");
  await expect(dialog.getByText("Brak bieżącego kierowcy")).toBeVisible();
  await expect(assignments).toHaveCount(0);
  await dialog.getByLabel("Stan przypisań pojazdu", { exact: true }).selectOption("history");
  await expect(assignments).toContainText("Ewa Historyczna");

  await dialog.getByRole("tab", { name: "Historia zmian", exact: true }).click();
  const events = dialog.getByRole("list", { name: "Zdarzenia pojazdu", exact: true });
  await expect(events).toContainText("Zarchiwizowano pojazd");
  await expect(events).toContainText("Dodano skan dokumentu pojazdu");
  await expect(events).toContainText("Zmieniono terminy badań / OC");
  const inspectionChange = events.getByRole("row").filter({ has: page.getByRole("rowheader", { name: "Badanie techniczne", exact: true }) });
  await expect(inspectionChange.getByRole("cell").first()).toContainText("brak");
  await expect(inspectionChange.getByRole("cell").last()).toContainText("31.03.2027");
  await expect(events).toContainText("Test editor");
  await dialog.getByRole("button", { name: "Zamknij szczegóły pojazdu", exact: true }).click();

  // Another account in a separate browser context reads the archived card without edit actions.
  const other = await browser.newContext();
  const viewer = await other.newPage();
  await login(viewer, "viewer");
  await viewer.getByLabel("Archiwum pojazdów").selectOption("archived");
  await viewer.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  const viewerDialog = viewer.getByRole("dialog", { name: "Pojazd E2E" });
  await viewerDialog.getByRole("tab", { name: "Przegląd", exact: true }).click();
  await viewerDialog.locator("summary").filter({ hasText: "Następne badanie" }).click();
  await expect(viewerDialog.getByRole("list", { name: "Skany: Badanie techniczne", exact: true })).toContainText("badanie-syntetyczne.png");
  await expect(viewerDialog.getByRole("button", { name: "Edytuj terminy", exact: true })).toHaveCount(0);
  await viewerDialog.getByRole("tab", { name: "Kierowca", exact: true }).click();
  await expect(viewerDialog.getByRole("list", { name: "Przypisania kierowców pojazdu", exact: true })).toContainText("Ewa Historyczna");
  await other.close();
});

test("etap07: audit and driver history errors are readable, retried, and never show a previous filter as current", async ({ page }) => {
  await login(page, "editor");
  await expect(page.getByRole("article", { name: "Kafelek Pojazd E2E", exact: true })).toBeVisible();
  await archivedCardWithHistory(page);

  // Vehicle tabs: one failed read with a support reference, then a successful retry.
  let failVehicleReads = true;
  await page.route(/\/api\/v1\/(audit\/events\?vehicle_id|fleet\/vehicles\/[^/]+\/assignments)/, route => failVehicleReads
    ? route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE", message: "synthetic" } }, headers: { "X-Correlation-ID": "synthetic-ref-07" } })
    : route.fallback());
  await page.reload();
  await page.getByLabel("Archiwum pojazdów").selectOption("archived");
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Pojazd E2E" });
  await dialog.getByRole("tab", { name: "Kierowca", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("Nie można pobrać historii kierowców tego pojazdu.");
  await expect(dialog.getByRole("alert")).toContainText("synthetic-ref-07");
  failVehicleReads = false;
  await dialog.getByRole("button", { name: "Ponów odczyt kierowców", exact: true }).click();
  await expect(dialog.getByRole("list", { name: "Przypisania kierowców pojazdu", exact: true })).toContainText("Ewa Historyczna");
  failVehicleReads = true;
  await dialog.getByRole("tab", { name: "Historia zmian", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("Nie można pobrać historii zmian pojazdu.");
  await expect(dialog.getByRole("list", { name: "Zdarzenia pojazdu", exact: true })).toHaveCount(0);
  failVehicleReads = false;
  await dialog.getByRole("button", { name: "Ponów odczyt", exact: true }).click();
  await expect(dialog.getByRole("list", { name: "Zdarzenia pojazdu", exact: true })).toContainText("Zarchiwizowano pojazd");
  await dialog.getByRole("button", { name: "Zamknij szczegóły pojazdu", exact: true }).click();

  // Global trail: a slow filtered read must not show the unfiltered rows as its result.
  let releaseFiltered = () => {};
  const filteredGate = new Promise<void>(resolve => { releaseFiltered = resolve; });
  await page.route(/\/api\/v1\/audit\/events\?.*entity_type=driver_assignment/, async route => {
    await filteredGate;
    await route.fallback();
  });
  await page.goto("/#audit");
  const trail = page.getByRole("list", { name: "Lista zdarzeń dziennika", exact: true });
  await expect(trail).toContainText("Zarchiwizowano pojazd");
  await page.getByLabel("Filtr rodzaju obiektu", { exact: true }).selectOption("driver_assignment");
  await expect(page.getByText("Pobieranie wpisów dziennika…")).toBeVisible();
  await expect(trail).toHaveCount(0);
  releaseFiltered();
  await expect(trail).toBeVisible();
  await expect(trail).not.toContainText("Zarchiwizowano pojazd");
  await expect(page.getByLabel("Filtr źródła zmiany", { exact: true }).locator("option[value=system]")).toHaveCount(1);

  // A failed global read and a failed author list each offer their own retry.
  let failTrail = true;
  await page.route(/\/api\/v1\/audit\/(events|actors)/, route => failTrail
    ? route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE", message: "synthetic" } } })
    : route.fallback());
  await page.getByRole("button", { name: "Wyczyść filtry", exact: true }).click();
  await expect(page.getByText("Nie można pobrać dziennika zmian.")).toBeVisible();
  await expect(trail).toHaveCount(0);
  failTrail = false;
  await page.getByRole("button", { name: "Ponów odczyt dziennika", exact: true }).click();
  await expect(trail).toContainText("Zarchiwizowano pojazd");
});
