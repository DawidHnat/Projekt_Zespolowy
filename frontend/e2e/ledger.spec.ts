import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

// SCRUM-71: monthly log of all vehicles on the real API. Synthetic data only.

function fixture(command: string) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", command], {
    cwd: "../backend",
    env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
    stdio: "pipe",
  });
}

async function openMileage(page: Page) {
  await page.goto("/#dashboard");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.locator(".main-shell")).toBeVisible();
  const menu = page.getByRole("button", { name: "Otwórz menu", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("navigation", { name: "Sekcje aplikacji" })
    .getByRole("link", { name: "Ewidencja przebiegu", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Ewidencja przebiegu\.?$/ })).toBeVisible();
}

const warsawDay = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Warsaw" }).format(new Date());

const tile = (page: Page, label: string) =>
  page.getByRole("region", { name: "Podsumowanie miesiąca" }).locator("dt", { hasText: label }).locator("+ dd");

test.beforeEach(async ({ page }) => {
  fixture("reset-case");
  await page.route("**/*", route =>
    new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-71: manual entry, WEBFLEET correction, exclusion and restore in the monthly view", async ({ page }) => {
  await openMileage(page);
  // The SCRUM-62 period view stays the default.
  const period = page.getByRole("tab", { name: "Okres pojazdu", exact: true });
  await expect(period).toHaveAttribute("aria-selected", "true");
  await expect(period).toHaveCSS("box-shadow", "none");
  await expect(period).not.toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await expect(page.getByText("Wybierz pojazd, aby obliczyć kilometry i sprawdzić wpisy.")).toBeVisible();

  await page.getByRole("tab", { name: "Miesiąc (wszystkie pojazdy)", exact: true }).click();
  const list = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" });
  const seeded = list.getByRole("listitem").filter({ hasText: "Pojazd E2E" }).filter({ hasText: "12,5 km" });
  await expect(seeded).toHaveCount(1);
  await expect(seeded).toContainText("Brak kierowcy");
  const trips = Number(await tile(page, "Trasy").textContent());

  // A manual entry without a driver: allowed, named as missing, counted as a trip but not in complete km.
  await page.getByRole("button", { name: "Dodaj ręczny wpis", exact: true }).click();
  const form = page.getByRole("form", { name: "Nowy ręczny wpis" });
  await form.getByRole("button", { name: /^Pojazd wpisu:/ }).click();
  await form.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await form.getByLabel("Początek").fill("07:30");
  await form.getByLabel("Koniec").fill("08:10");
  await form.getByLabel(/^Miejsce rozpoczęcia/).fill("Biuro testowe");
  await form.getByLabel(/^Miejsce zakończenia/).fill("Magazyn testowy");
  await form.getByLabel("Długość przejazdu (km)").fill("abc");
  await form.getByRole("button", { name: "Dodaj wpis", exact: true }).click();
  await expect(form.getByRole("alert")).toContainText("kilometrach");
  await form.getByLabel("Długość przejazdu (km)").fill("20,5");
  await form.getByLabel(/^Cel przejazdu/).fill("Dostawa testowa");
  await form.getByRole("button", { name: "Dodaj wpis", exact: true }).click();
  await expect(page.getByText("Dodano ręczny wpis do ewidencji.")).toBeVisible();
  const manual = list.getByRole("listitem").filter({ hasText: "Biuro testowe" });
  await expect(manual).toContainText("Ręczny");
  await expect(manual).toContainText("Brak kierowcy");
  await expect(manual).toContainText("20,5 km");
  await expect(tile(page, "Trasy")).toHaveText(String(trips + 1));
  // Directions between the saved places, not a historical track.
  const directions = manual.getByRole("link", { name: /Wskazówki/ });
  await expect(directions).toHaveAttribute("href", /google\.com\/maps\/dir\/.*origin=Biuro/);
  await expect(directions).toHaveAttribute("title", /nie rzeczywisty ślad/);

  // A WEBFLEET correction keeps the source visible.
  await seeded.getByRole("button", { name: "Edytuj", exact: true }).click();
  const source = page.getByRole("form", { name: "Przejazd WEBFLEET" });
  await expect(source.getByText("Data, godziny i pojazd pochodzą z WEBFLEET.", { exact: false })).toBeVisible();
  await expect(source.getByLabel("Początek")).toHaveCount(0);
  await source.getByLabel(/^Miejsce zakończenia/).fill("Klient testowy");
  await source.getByRole("button", { name: "Zapisz wpis", exact: true }).click();
  await expect(source.getByText("Zmiany wpisu zostały zapisane.")).toBeVisible();
  await expect(seeded).toContainText("Skorygowany");
  await expect(seeded).toContainText("Klient testowy");
  await source.getByRole("button", { name: "Zamknij", exact: true }).click();

  // Exclusion needs a reason, leaves the totals and can be restored.
  await manual.getByRole("button", { name: "Wyłącz", exact: true }).click();
  const exclude = page.getByRole("form", { name: "Wyłączenie wpisu" });
  await exclude.getByRole("button", { name: "Wyłącz z ewidencji", exact: true }).click();
  await expect(exclude.getByRole("alert")).toContainText("Podaj powód");
  await exclude.getByLabel("Powód wyłączenia").fill("Przejazd prywatny");
  await exclude.getByRole("button", { name: "Wyłącz z ewidencji", exact: true }).click();
  await expect(manual).toHaveCount(0);
  await expect(tile(page, "Trasy")).toHaveText(String(trips));
  await page.getByLabel("Pokaż tylko wyłączone").check();
  const hidden = list.getByRole("listitem").filter({ hasText: "Biuro testowe" });
  await expect(hidden).toContainText("Wyłączony: Przejazd prywatny");
  await hidden.getByRole("button", { name: "Przywróć", exact: true }).click();
  await expect(page.getByText("Wpis przywrócono do ewidencji.")).toBeVisible();
  await page.getByLabel("Pokaż tylko wyłączone").uncheck();
  await expect(list.getByRole("listitem").filter({ hasText: "Biuro testowe" })).toHaveCount(1);

  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))).toEqual([]);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("SCRUM-71: a viewer reads the monthly view without edit actions", async ({ page }) => {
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
  const row = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" }).getByRole("listitem")
    .filter({ hasText: "Pojazd E2E" }).first();
  await expect(row).toBeVisible();
  await expect(page.getByRole("button", { name: "Dodaj ręczny wpis" })).toHaveCount(0);
  await expect(row.getByRole("button", { name: "Wyłącz", exact: true })).toHaveCount(0);
  await row.getByRole("button", { name: "Szczegóły", exact: true }).click();
  await expect(page.getByText("Masz dostęp tylko do odczytu.")).toBeVisible();
});

test("SCRUM-71: drafts are protected, a failed month shows no stale rows, a conflict reloads by id", async ({ page }) => {
  await openMileage(page);
  await page.getByRole("tab", { name: "Miesiąc (wszystkie pojazdy)", exact: true }).click();
  const list = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" });
  await expect(list.getByRole("listitem").filter({ hasText: "Pojazd E2E" }).first()).toBeVisible();

  // An unsaved draft blocks every way out: sorting, searching and switching the view.
  await page.getByRole("button", { name: "Dodaj ręczny wpis", exact: true }).click();
  const form = page.getByRole("form", { name: "Nowy ręczny wpis" });
  await form.getByLabel(/^Cel przejazdu/).fill("Szkic testowy");
  await expect(page.getByLabel("Sortowanie")).toBeDisabled();
  await expect(page.getByLabel("Szukaj", { exact: true })).toBeDisabled();
  await expect(page.getByRole("tab", { name: "Okres pojazdu", exact: true })).toBeDisabled();
  await form.getByRole("button", { name: "Anuluj zmiany", exact: true }).click();
  await form.getByRole("button", { name: "Zamknij", exact: true }).click();
  await expect(page.getByLabel("Sortowanie")).toBeEnabled();

  // A conflict is resolved from the entry itself, read by its id.
  const manual = await page.request.post("/api/v1/trips/manual", {
    headers: { Origin: new URL(page.url()).origin },
    data: { vehicle_id: "11111111-1111-4111-8111-111111111111", day: warsawDay(), start_label: "Konflikt start" },
  });
  expect(manual.status()).toBe(201);
  const created = await manual.json();
  await page.getByLabel("Sortowanie").selectOption("newest");
  const row = list.getByRole("listitem").filter({ hasText: "Konflikt start" });
  await row.getByRole("button", { name: "Edytuj", exact: true }).click();
  const editor = page.getByRole("form", { name: "Ręczny wpis" });
  const other = await page.request.patch(`/api/v1/trips/${created.id}/entry`, {
    headers: { Origin: new URL(page.url()).origin },
    data: { version: created.version, purpose: "Zmiana innej osoby" },
  });
  expect(other.status()).toBe(200);
  await editor.getByLabel(/^Opis/).fill("Mój opis");
  await editor.getByRole("button", { name: "Zapisz wpis", exact: true }).click();
  await expect(editor.getByRole("alert")).toContainText("Ktoś zmienił ten wpis");
  await editor.getByRole("button", { name: "Wczytaj bieżącą wersję", exact: true }).click();
  await expect(editor.getByText(/Wczytano bieżącą wersję/)).toBeVisible();
  await expect(editor.getByLabel(/^Opis/)).toHaveValue("Mój opis");
  // A field the user did not touch takes the other person's value instead of erasing it.
  await expect(editor.getByLabel(/^Cel przejazdu/)).toHaveValue("Zmiana innej osoby");
  await editor.getByRole("button", { name: "Zapisz wpis", exact: true }).click();
  await expect(editor.getByText("Zmiany wpisu zostały zapisane.")).toBeVisible();
  await editor.getByRole("button", { name: "Zamknij", exact: true }).click();

  // A failed read of another month never leaves the previous rows under the new heading.
  await page.route("**/api/v1/trips/ledger?*", async route => {
    const month = new URL(route.request().url()).searchParams.get("month")!;
    if (month !== warsawDay().slice(0, 7)) {
      await route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE", message: "x" } } });
      return;
    }
    await route.fallback();
  });
  const monthSelect = page.getByRole("combobox", { name: /^Miesiąc/ });
  const current = Number(await monthSelect.inputValue());
  if (current > 1) await monthSelect.selectOption(String(current - 1));
  else await page.getByRole("combobox", { name: /^Rok/ }).selectOption(String(Number(warsawDay().slice(0, 4)) - 1));
  await expect(page.getByRole("alert").filter({ hasText: "Nie można pobrać ewidencji miesiąca." })).toBeVisible();
  await expect(list).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Podsumowanie miesiąca" })).toHaveCount(0);
});

test("SCRUM-71: a pending search and an entry moved by someone else keep the open draft", async ({ page }) => {
  await openMileage(page);
  await page.getByRole("tab", { name: "Miesiąc (wszystkie pojazdy)", exact: true }).click();
  const list = page.getByRole("list", { name: "Wpisy ewidencji miesiąca" });
  await expect(list.getByRole("listitem").filter({ hasText: "Pojazd E2E" }).first()).toBeVisible();

  // Search typed, editor opened before the debounce fires: the draft survives it.
  await page.getByLabel("Szukaj", { exact: true }).fill("zzz-brak");
  await page.getByRole("button", { name: "Dodaj ręczny wpis", exact: true }).click();
  const form = page.getByRole("form", { name: "Nowy ręczny wpis" });
  await form.getByLabel(/^Cel przejazdu/).fill("Szkic po wyszukiwaniu");
  await page.waitForTimeout(700);
  await expect(form.getByLabel(/^Cel przejazdu/)).toHaveValue("Szkic po wyszukiwaniu");
  await form.getByRole("button", { name: "Anuluj zmiany", exact: true }).click();
  await form.getByRole("button", { name: "Zamknij", exact: true }).click();
  // The typed search applies after the editor is closed.
  await expect(page.getByText("Brak wpisów w tym miesiącu")).toBeVisible();
  await page.getByLabel("Szukaj", { exact: true }).fill("");

  // Another person moves the edited entry to the previous month.
  const origin = new URL(page.url()).origin;
  const created = await (await page.request.post("/api/v1/trips/manual", {
    headers: { Origin: origin },
    data: { vehicle_id: "11111111-1111-4111-8111-111111111111", day: warsawDay(), start_label: "Przeniesiony start" },
  })).json();
  await page.getByRole("combobox", { name: /^Sortowanie/ }).selectOption("newest");
  const row = list.getByRole("listitem").filter({ hasText: "Przeniesiony start" });
  await row.getByRole("button", { name: "Edytuj", exact: true }).click();
  const editor = page.getByRole("form", { name: "Ręczny wpis" });
  const [year, month] = warsawDay().split("-").map(Number);
  const previous = month === 1 ? `${year - 1}-12-15` : `${year}-${String(month - 1).padStart(2, "0")}-15`;
  const moved = await page.request.patch(`/api/v1/trips/${created.id}/entry`, {
    headers: { Origin: origin },
    data: { version: created.version, day: previous },
  });
  expect(moved.status()).toBe(200);
  await editor.getByLabel(/^Cel przejazdu/).fill("Mój cel po przeniesieniu");
  await editor.getByRole("button", { name: "Zapisz wpis", exact: true }).click();
  await expect(editor.getByRole("alert")).toContainText("Ktoś zmienił ten wpis");
  await editor.getByRole("button", { name: "Wczytaj bieżącą wersję", exact: true }).click();
  await expect(editor.getByText(/Wczytano bieżącą wersję/)).toBeVisible();
  await expect(row).toHaveCount(0);
  await expect(editor.getByLabel(/^Cel przejazdu/)).toHaveValue("Mój cel po przeniesieniu");
  await editor.getByRole("button", { name: "Zapisz wpis", exact: true }).click();
  await expect(editor.getByText("Zmiany wpisu zostały zapisane.")).toBeVisible();
  const saved = await (await page.request.get(`/api/v1/trips/${created.id}/entry`)).json();
  expect(saved.purpose).toBe("Mój cel po przeniesieniu");
  expect(saved.day).toBe(previous);
});

test("SCRUM-225: picker motion runs once per opening and respects reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await openMileage(page);
  const picker = page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true });
  const options = page.locator(".vehicle-picker-options").first();
  const search = page.getByRole("searchbox", { name: "Szukaj pojazdu" });
  await picker.press("Enter");
  await expect(options).toHaveCSS("animation-name", "ff-dropdown");
  await options.evaluate(async node => {
    await Promise.all(node.getAnimations().map(animation => animation.finished));
    node.addEventListener("animationstart", () => node.setAttribute("data-replayed", "true"));
  });
  const filtered = page.waitForResponse("**/fleet/vehicles?q=E2E&*");
  await search.fill("E2E");
  await filtered;
  await expect(options.getByRole("radio", { name: /Pojazd E2E/ }).first()).toBeAttached();
  await expect(options).not.toHaveAttribute("data-replayed", "true");
  await search.press("Escape");
  await expect(picker).toBeFocused();
  await expect(options).toBeHidden();

  await page.emulateMedia({ reducedMotion: "reduce" });
  await picker.press("Enter");
  await expect(options).toBeVisible();
  await expect(options).toHaveCSS("animation-name", "none");
  await expect(picker.locator("svg").last()).toHaveCSS("transition-duration", "0s");
  await page.keyboard.press("Escape");
  await expect(options).toBeHidden();
  await page.getByRole("tab", { name: /Miesiąc/ }).click();
  await expect(page.locator(".mileage-filters")).toHaveCSS("animation-name", "none");
});
