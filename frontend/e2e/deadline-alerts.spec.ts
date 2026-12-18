import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

// SCRUM-69: deadline centre on the real local API, synthetic database, two accounts.
const origin = { Origin: "http://127.0.0.1:54173" };

function warsawDay(offset: number) {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit" })
    .formatToParts(new Date());
  const day = new Date(Date.UTC(Number(parts[0].value), Number(parts[2].value) - 1, Number(parts[4].value) + offset));
  return day.toISOString().slice(0, 10);
}

async function login(page: Page, role: "editor" | "viewer") {
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.goto("/#alerts");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
}

async function setDates(page: Page, dates: Record<string, string | null>) {
  const vehicles = await (await page.request.get("/api/v1/fleet/vehicles?q=Pojazd%20E2E")).json();
  const vehicle = vehicles.items.find((item: { name: string }) => item.name === "Pojazd E2E");
  const docs = `/api/v1/fleet/vehicles/${vehicle.id}/documents`;
  const state = await (await page.request.get(docs)).json();
  const saved = await page.request.patch(`${docs}/dates`, { headers: origin, data: { ...dates, card_version: state.card_version } });
  expect(saved.ok()).toBeTruthy();
}

test.beforeEach(() => {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
});

test("SCRUM-69: card dates raise shared cases; states, reasons, private reads and date changes", async ({ page, browser }) => {
  await login(page, "editor");
  await expect(page.getByRole("heading", { name: /^Alerty\.?$/, level: 1 })).toBeVisible();
  await setDates(page, { inspection_due_on: warsawDay(-2), insurance_due_on: warsawDay(5) });
  await page.reload();
  if (test.info().project.name === "mobile") {
    const toggle = page.getByRole("button", { name: "Filtry", exact: true });
    const kind = page.getByLabel("Typ terminu");
    await expect(kind).toBeHidden();
    await toggle.click();
    await expect(kind).toBeVisible();
    await toggle.click();
    await expect(kind).toBeHidden();
  }
  const list = page.getByRole("list", { name: "Alerty terminów" });
  const inspection = list.getByRole("listitem").filter({ hasText: "Badanie techniczne" });
  const insurance = list.getByRole("listitem").filter({ hasText: "Polisa OC" });
  await expect(inspection).toContainText("2 dni po terminie");
  await expect(inspection).toContainText("Po terminie");
  await expect(insurance).toContainText("za 5 dni");
  await expect(insurance).toContainText("Pilne");
  const tiles = page.getByLabel("Podsumowanie alertów terminów");
  await expect(tiles.locator(".deadline-tile-open dd")).toHaveText("2");
  await expect(tiles.locator(".deadline-tile-overdue dd")).toHaveText("1");

  // Moving to "Do zrobienia" keeps the case open; marking it done needs a reason.
  await insurance.getByRole("button", { name: "Do zrobienia" }).click();
  await expect(insurance).toContainText("Do zrobienia");
  await expect(tiles.locator(".deadline-tile-open dd")).toHaveText("2");
  await expect(tiles.locator(".deadline-tile-todo dd")).toHaveText("1");
  await inspection.getByText("Więcej", { exact: true }).click();
  await inspection.getByRole("button", { name: "Wykonane…" }).click();
  await inspection.getByLabel("Powód obsłużenia bez zmiany terminu").fill("Badanie umówione na jutro");
  await inspection.getByRole("button", { name: "Oznacz jako wykonany" }).click();
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await page.getByLabel("Stan alertu terminu").selectOption("done");
  await expect(list.getByRole("listitem").first()).toContainText("Obsłużony bez zmiany terminu: Badanie umówione na jutro");
  await expect(list.getByRole("listitem").first()).toContainText("Po terminie");
  await page.getByLabel("Stan alertu terminu").selectOption("active");
  await insurance.getByRole("button", { name: "Oznacz jako przeczytany" }).click();
  await expect(insurance).not.toContainText("Nieprzeczytany");

  // A second account shares the state but has its own reading and no edit actions.
  const other = await browser.newContext();
  const viewer = await other.newPage();
  await login(viewer, "viewer");
  const viewerItem = viewer.getByRole("list", { name: "Alerty terminów" }).getByRole("listitem").first();
  await expect(viewerItem).toContainText("Do zrobienia");
  await expect(viewerItem).toContainText("Nieprzeczytany");
  await expect(viewerItem.getByRole("button", { name: "Wykonane…" })).toHaveCount(0);
  await expect(viewerItem.getByRole("button", { name: "Otwórz pojazd" })).toBeVisible();
  await other.close();

  // Changing the OC date beyond the window (the same card field) resolves the case.
  await setDates(page, { insurance_due_on: warsawDay(120) });
  await page.getByRole("button", { name: "Odśwież", exact: true }).first().click();
  await expect(list).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Brak alertów terminów w tym widoku", exact: true })).toBeVisible();
  await page.getByLabel("Stan alertu terminu").selectOption("done");
  await expect(page.getByRole("list", { name: "Alerty terminów" })).toContainText(`Rozwiązany zmianą terminu na ${warsawDay(120).split("-").reverse().join(".")}`);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
