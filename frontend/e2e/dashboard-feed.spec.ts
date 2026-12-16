import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";
import { previousDay, warsawDay } from "../src/features/trips/model/trip-day";

const headers = { Origin: "http://127.0.0.1:54173" };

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
  await feed.getByRole("button", { name: /Następna strona/ }).click();
  await expect(rows).toHaveCount(2);
  await expect(rows.last()).toContainText(cars.items[10].name);
  await feed.getByRole("combobox").selectOption("25");
  await expect(rows).toHaveCount(12);
  await expect(feed).not.toContainText("Starsza trasa");
  await expect(feed).toContainText("Brak dystansu");
  await expect(feed).toContainText("1–12 z 12");
  await alerts.getByRole("button", { name: /Badanie techniczne/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("tab", { name: "Przegląd", exact: true })).toHaveAttribute("aria-selected", "true");
  await dialog.getByRole("button", { name: "Zamknij szczegóły pojazdu" }).click();
  await alerts.getByRole("link", { name: "Wszystkie alerty" }).click();
  await expect(page.getByRole("list", { name: "Alerty terminów" }).getByRole("listitem")).toHaveCount(2);
});
