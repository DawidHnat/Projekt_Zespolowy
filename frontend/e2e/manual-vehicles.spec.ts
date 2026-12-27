import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";
import { pauseBrowserClock } from "./fixtures/browser-clock";

function resetDatabase() {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend",
    env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true", SYNC_ENABLED: "false" },
  });
}

async function logout(page: Page) {
  const openMenu = page.getByRole("button", { name: "Otwórz menu" });
  if (await openMenu.isVisible()) await openMenu.click();
  await page.getByRole("button", { name: "Wyloguj się" }).click();
}

test.beforeEach(() => {
  resetDatabase();
});

test("SCRUM-85: editor adds manual vehicle without WEBFLEET GPS, validates fields, preserves card on reopen, and viewer is read-only", async ({ page }) => {
  await page.goto("/#vehicles");
  await page.getByLabel("Login").fill("e2e-editor");
  await page.getByLabel("Hasło").fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się" }).click();

  await page.getByRole("button", { name: "Dodaj pojazd ręcznie" }).click();
  const dialog = page.getByRole("dialog", { name: "Dodaj pojazd bez lokalizatora" });
  await expect(dialog).toBeVisible();

  // Delay the next frame to expose a late validation focus stealing the next fill.
  await pauseBrowserClock(page);
  await dialog.getByRole("button", { name: "Utwórz pojazd" }).click();
  await expect(dialog.getByText("Podaj nazwę pojazdu.")).toBeVisible();
  await expect(dialog.getByText("Podaj numer rejestracyjny.")).toBeVisible();

  const name = dialog.getByLabel("Nazwa pojazdu", { exact: true });
  const fuel = dialog.getByLabel("Paliwo", { exact: true });
  await expect(name).toBeFocused();
  await name.fill("Toyota Corolla Ręczna");
  await dialog.getByLabel("Numer rejestracyjny").fill("GD 850MN");
  await dialog.getByLabel("Marka").fill("Toyota");
  await dialog.getByLabel("Model").fill("Corolla");
  await fuel.focus();
  await page.clock.runFor(32);
  await expect(fuel).toBeFocused();
  await page.clock.resume();
  await fuel.fill("hybryda");
  await expect(name).toHaveValue("Toyota Corolla Ręczna");
  await expect(fuel).toHaveValue("hybryda");
  await dialog.locator("summary").filter({ hasText: "Leasing" }).click();
  await dialog.locator("summary").filter({ hasText: "Terminy i przebieg" }).click();
  await dialog.locator("summary").filter({ hasText: "Parametry i prawo jazdy" }).click();
  await dialog.getByLabel("Firma leasingowa").fill("EFL Leasing");
  await dialog.getByLabel("Przebieg ręczny w km (opcjonalnie)").fill("34500");

  const grossWeight = dialog.getByLabel("DMC w kg (opcjonalnie)", { exact: true });
  for (const invalid of ["0", "120001"]) {
    await grossWeight.fill(invalid);
    await dialog.getByRole("button", { name: "Utwórz pojazd", exact: true }).click();
    await expect(grossWeight).toHaveAttribute("aria-invalid", "true");
  }
  await grossWeight.fill("120000");

  // Pick odometer date via shared DatePicker calendar (no manual typing in date trigger).
  await dialog.getByRole("button", { name: /Data odczytu przebiegu/ }).click();
  await dialog
    .getByRole("dialog", { name: /Wybierz datę: Data odczytu/ })
    .locator(".flatpickr-day.today")
    .click();

  await dialog.getByRole("button", { name: "Utwórz pojazd" }).click();

  // Details dialog opens automatically with saved manual card data and no fake GPS.
  const details = page.getByRole("dialog", { name: "Toyota Corolla Ręczna", exact: true });
  await expect(details).toBeVisible();
  await expect(details.getByText("Ręczny (bez lokalizatora WEBFLEET)")).toBeVisible();
  await expect(details.getByText("EFL Leasing")).toBeVisible();
  await expect(details.getByText("hybryda", { exact: true })).toBeVisible();
  await details.getByRole("button", { name: "Zamknij szczegóły pojazdu" }).click();

  // Reopen from tile to verify persistence and absence of fake GPS.
  const tile = page.getByLabel("Kafelek Toyota Corolla Ręczna");
  await expect(tile).toContainText("GD 850MN · Ręczny");
  await expect(tile).toContainText("34 500 km");
  await expect(tile).toContainText("Brak GPS");
  await page.getByRole("button", { name: "Szczegóły: Toyota Corolla Ręczna" }).click();
  await expect(details.getByText("EFL Leasing")).toBeVisible();
  await details.getByRole("button", { name: "Zamknij szczegóły pojazdu" }).click();

  // A viewer can request an explanation, while creation stays inaccessible.
  await logout(page);
  await page.getByLabel("Login").fill("e2e-viewer");
  await page.getByLabel("Hasło").fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się" }).click();
  await page.goto("/#vehicles");
  const add = page.getByRole("button", { name: "Dodaj pojazd ręcznie" });
  await expect(add).toHaveAttribute("aria-disabled", "true");
  await add.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Brak uprawnień" }).getByRole("alert")).toContainText("Nie masz uprawnień do tej operacji");
  await page.getByRole("button", { name: "Zamknij komunikat" }).click();
  await expect(page.getByRole("dialog", { name: "Dodaj pojazd bez lokalizatora" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Toyota Corolla Ręczna" })).toBeVisible();
});

for (const theme of ["light", "dark"] as const) {
  test(`SCRUM-210: clear vehicle form and grouped source details ${theme}`, async ({ page }) => {
    await page.goto("/#vehicles");
    await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
    await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
    await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
    await page.goto("/#settings");
    await page.getByRole("button", { name: theme === "dark" ? "Ciemny" : "Jasny", exact: true }).click();
    await page.getByRole("button", { name: theme === "dark" ? "Szkło" : "Klasyczny", exact: true }).click();
    await page.goto("/#vehicles");
    await page.getByRole("button", { name: "Dodaj pojazd ręcznie", exact: true }).click();
    const form = page.getByRole("dialog", { name: "Dodaj pojazd bez lokalizatora", exact: true });
    await expect(form.getByLabel("Nazwa pojazdu", { exact: true })).toBeFocused();
    await expect(form.locator("details[open]")).toHaveCount(0);
    expect((await form.boundingBox())!.width).toBeLessThanOrEqual(800);
    const check = async () => {
      const result = await new AxeBuilder({ page }).include("dialog[open]").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      expect(result.violations.map(v => ({ id: v.id, nodes: v.nodes.map(n => n.target) }))).toEqual([]);
      expect(await form.evaluate(node => node.scrollWidth <= node.clientWidth)).toBeTruthy();
    };
    await check();
    await page.screenshot({ path: test.info().outputPath(`vehicle-create-${theme}.png`) });
    await form.getByLabel("Nazwa pojazdu", { exact: true }).fill("Syntetyczny pojazd");
    await form.getByLabel("Numer rejestracyjny", { exact: true }).fill("SYN 210");
    await form.locator("summary").filter({ hasText: "Parametry i prawo jazdy" }).click();
    await form.getByLabel("DMC w kg (opcjonalnie)", { exact: true }).fill("0");
    await form.locator("summary").filter({ hasText: "Parametry i prawo jazdy" }).click();
    await form.getByRole("button", { name: "Utwórz pojazd", exact: true }).click();
    await expect(form.getByLabel("DMC w kg (opcjonalnie)", { exact: true })).toBeFocused();
    await expect(form.getByLabel("DMC w kg (opcjonalnie)", { exact: true })).toHaveAttribute("aria-invalid", "true");
    page.once("dialog", prompt => prompt.accept());
    await form.getByRole("button", { name: "Anuluj", exact: true }).click();
    const path = "/api/v1/fleet/vehicles/11111111-1111-4111-8111-111111111111";
    const original = await (await page.request.get(path)).json();
    await page.route(`**${path}`, route => route.fulfill({ json: { ...original, name: "????", license_plate: "PY48794", make: null, model: null, vehicle_type: "heavyweight_truck_trailer" } }));
    // Check the first frame deterministically, even when both entry animations overlap.
    const pauseEntry = await page.addStyleTag({
      content: "dialog.vehicle-details-dialog[open], .vehicle-details-content:not([hidden]) { animation-play-state: paused; }",
    });
    await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
    const details = page.getByRole("dialog", { name: "PY48794", exact: true });
    await expect(details.getByText("Zestaw ciężarowy", { exact: true })).toBeVisible();
    await expect(details.getByText("????", { exact: true })).toHaveCount(0);
    await expect(details.getByRole("button", { name: "Edytuj kartotekę", exact: true })).toBeInViewport();
    await expect(details).toHaveCSS("opacity", "1");
    await expect(details.getByRole("tabpanel")).toHaveCSS("opacity", "1");
    await pauseEntry.evaluate(style => (style as HTMLStyleElement).remove());
    const a11y = await new AxeBuilder({ page }).include("dialog[open]").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(a11y.violations.map(v => ({ id: v.id, nodes: v.nodes.map(n => n.target) }))).toEqual([]);
    expect(await details.evaluate(node => node.scrollWidth <= node.clientWidth)).toBeTruthy();
    await page.screenshot({ path: test.info().outputPath(`vehicle-details-${theme}.png`) });
  });
}
