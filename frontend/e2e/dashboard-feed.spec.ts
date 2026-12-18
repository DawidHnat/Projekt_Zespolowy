import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";
import { previousDay, warsawDay } from "../src/features/trips/model/trip-day";

const headers = { Origin: "http://127.0.0.1:54173" };

// Delay the real result, leaving later requests for a different size unblocked.
async function holdTenRows(page: Page) {
  let release!: () => void;
  const wait = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/trips/latest?*page_size=10", async route => {
    await wait;
    await route.continue();
  }, { times: 1 });
  return release;
}

test("SCRUM-224: dashboard shows open deadlines and pages through vehicles across dates", async ({ page }) => {
  for (const command of ["reset-case", "drivers-case"]) {
    execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", command], {
      cwd: "../backend",
      env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
      stdio: "pipe",
    });
  }
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1"
    ? route.continue() : route.abort());
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();

  const cars = await (await page.request.get("/api/v1/fleet/vehicles?q=Auto%20kierowcy&page_size=11")).json();
  expect(cars.items).toHaveLength(11);
  const documents = `/api/v1/fleet/vehicles/${cars.items[0].id}/documents`;
  const state = await (await page.request.get(documents)).json();
  const saved = await page.request.patch(`${documents}/dates`, {
    headers, data: { card_version: state.card_version, inspection_due_on: previousDay(warsawDay()), insurance_due_on: warsawDay() },
  });
  expect(saved.ok()).toBeTruthy();

  const addTrip = async (id: string, day: string, start: string) => {
    const response = await page.request.post("/api/v1/trips/manual", {
      headers, data: { vehicle_id: id, day, start_time: "08:00", start_label: start, end_label: "Magazyn" },
    });
    expect(response.status()).toBe(201);
  };
  let day = previousDay(warsawDay());
  for (const car of cars.items) {
    await addTrip(car.id, day, "Biuro");
    day = previousDay(day);
  }
  await addTrip(cars.items[0].id, day, "Starsza trasa");
  await page.reload();

  await page.emulateMedia({ reducedMotion: "no-preference" });
  const alerts = page.getByRole("region", { name: "Alerty i aktywność" });
  await expect(alerts.getByRole("listitem").first()).toContainText("1 dzień po terminie");
  await expect(alerts).toContainText("Badanie techniczne");
  await expect(alerts).toContainText("Polisa OC");
  await expect(alerts).toContainText("termin dzisiaj");

  const feed = page.getByRole("region", { name: "Ostatnie przejazdy" });
  const rows = feed.getByRole("listitem");
  await expect(feed.getByRole("button", { name: /Wczoraj|Dzisiaj|Dzień ostatnich/ })).toHaveCount(0);
  await expect(rows).toHaveCount(10);
  await expect(rows.nth(1)).toContainText(cars.items[0].name);
  const next = feed.getByRole("button", { name: /Następna strona/ });
  const list = feed.getByRole("list");
  const footer = feed.getByRole("navigation");
  const footerTop = () => footer.evaluate(node =>
    node.getBoundingClientRect().top - node.closest(".widget")!.getBoundingClientRect().top);
  const before = await footerTop();
  const release = await holdTenRows(page);
  await list.evaluate(node => { node.scrollTop = node.scrollHeight; });
  await next.focus();
  await next.press("Enter");
  try {
    await expect(list).toHaveAttribute("aria-busy", "true");
    await expect(next).toBeDisabled();
    await expect(next).toBeFocused();
    await expect(rows).toHaveCount(10);
    await expect(footer).toContainText("1 / 2");
    await expect(footer.getByText("Pobieranie…")).toBeVisible();
    expect(await footerTop()).toBeCloseTo(before, 0);
  } finally {
    release();
  }
  await expect(rows).toHaveCount(2);
  await expect(next).toBeFocused();
  await expect(list).toHaveAttribute("aria-busy", "false");
  await expect(footer).toContainText("11–12 z 12");
  expect(await list.evaluate(node => node.scrollTop)).toBe(0);
  await expect(rows.last()).toContainText(cars.items[10].name);
  await page.route("**/trips/latest?*", route => route.abort(), { times: 1 });
  await feed.getByRole("combobox").selectOption("25");
  await expect(feed).toContainText("Nie można pobrać przejazdów");
  await expect(rows).toHaveCount(0);
  await feed.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await expect(rows).toHaveCount(12);
  await expect(feed).not.toContainText("Starsza trasa");
  await expect(feed).toContainText("Brak dystansu");
  await expect(feed).toContainText("1–12 z 12");

  // A new choice supersedes the pending one without resetting the select.
  const size = feed.getByRole("combobox");
  const resume = await holdTenRows(page);
  try {
    await size.selectOption("10");
    await expect(list).toHaveAttribute("aria-busy", "true");
    await expect(size).toHaveValue("10");
    await expect(rows).toHaveCount(12);
    await size.selectOption("50");
    await expect(list).toHaveAttribute("aria-busy", "false");
  } finally {
    resume();
  }
  await expect(size).toHaveValue("50");
  await expect(rows).toHaveCount(12);

  await alerts.getByRole("button", { name: /Badanie techniczne/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("tab", { name: "Przegląd", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(dialog).toHaveCSS("animation-name", "ff-dialog");
  const tab = dialog.getByRole("tab", { name: "Przegląd", exact: true });
  // Measure layout independently of the dialog's short entrance translation.
  const tabTop = () => tab.evaluate(node =>
    (node as HTMLElement).offsetTop + node.closest("dialog")!.offsetTop);
  const position = await tabTop();
  await tab.press("Home");
  await page.keyboard.press("End");
  await expect(dialog.getByRole("tab", { name: "Podróże" })).toBeFocused();
  await expect(dialog.getByRole("tabpanel")).toHaveCSS("animation-name", "ff-reveal");
  expect(await tabTop()).toBe(position);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await alerts.getByRole("button", { name: /Badanie techniczne/ }).click();
  await expect(dialog).toHaveCSS("animation-name", "none");
  await expect(dialog.getByRole("tabpanel")).toHaveCSS("animation-name", "none");
  await dialog.getByRole("button", { name: "Zamknij szczegóły pojazdu" }).click();
  await alerts.getByRole("link", { name: "Wszystkie alerty" }).click();
  await expect(page.getByRole("list", { name: "Alerty terminów" }).getByRole("listitem")).toHaveCount(2);
});
