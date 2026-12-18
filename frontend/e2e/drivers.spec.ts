import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { test, expect, request, type Page } from "@playwright/test";
import { pauseBrowserClock } from "./fixtures/browser-clock";

const origin = { Origin: "http://127.0.0.1:54173" };
function fixture(command: string) {
  execFileSync(
    process.env.E2E_PYTHON || "python3",
    ["tests/e2e_server.py", command],
    {
      cwd: "../backend",
      env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
      stdio: "pipe",
    },
  );
}
async function login(page: Page, role = "editor") {
  await page.goto("/#drivers");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page
    .getByLabel("Hasło", { exact: true })
    .fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Kartoteka kierowców", exact: true }),
  ).toBeVisible();
}
async function createPerson(page: Page, identifier = "SYN-CREATE") {
  await page
    .getByRole("button", { name: "Dodaj kierowcę", exact: true })
    .click();
  const form = page.getByRole("form", { name: "Nowy kierowca", exact: true });
  await expect(form.getByLabel("Imię", { exact: true })).toBeFocused();
  await form.getByLabel("Imię", { exact: true }).fill("Zofia");
  await form.getByLabel("Nazwisko", { exact: true }).fill("Żółć");
  await form
    .getByLabel("Identyfikator kierowcy", { exact: true })
    .fill(identifier);
  await form.getByLabel("Numer telefonu", { exact: true }).fill("435322245");
  return form;
}
async function axe(page: Page, state: string) {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(
    result.violations.map((v) => ({
      id: v.id,
      targets: v.nodes.map((n) => n.target),
    })),
    state,
  ).toEqual([]);
}
test.beforeEach(async ({ page }) => {
  fixture("reset-case");
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "127.0.0.1"
      ? route.continue()
      : route.abort(),
  );
});

test("SCRUM-42 + SCRUM-49: profile sign-out revokes a session that can read driver assignments", async ({ page }) => {
  fixture("drivers-case");
  await login(page);
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  const card = page.getByRole("dialog");
  await expect(card.getByRole("heading", { name: "Anna Test00", exact: true })).toBeVisible();
  await card.getByRole("tab", { name: /Pojazdy/ }).click();
  await expect(card.getByText(/Bieżące przypisania: [1-9]/)).toBeVisible();

  const other = await request.newContext({ baseURL: origin.Origin, extraHTTPHeaders: origin });
  try {
    const signedIn = await other.post("/api/v1/auth/login", {
      data: { username: "e2e-editor", password: "synthetic-e2e-password" },
    });
    expect(signedIn.status()).toBe(200);
    const directory = "/api/v1/drivers/search";
    const search = { data: { q: "Anna Test00", page: 1, page_size: 10 } };
    const before = await other.post(directory, search);
    expect(before.status()).toBe(200);
    expect((await before.json()).items).toHaveLength(1);

    await page.goto("/#profile");
    await page.getByRole("button", { name: "Wyloguj wszystkie urządzenia", exact: true }).click();
    await page.getByRole("button", { name: "Potwierdź wylogowanie wszystkich sesji", exact: true }).click();
    await expect(page.getByRole("button", { name: "Zaloguj się", exact: true })).toBeVisible();

    const revoked = await other.post(directory, search);
    expect(revoked.status()).toBe(401);
    expect(await revoked.json()).not.toHaveProperty("items");
  } finally {
    await other.dispose();
  }
});

test("drivers: create, inline validation, failed save retry, duplicate identifier and durable profile", async ({
  page,
}) => {
  await login(page);
  await expect(
    page.getByText("Brak kierowców w tym widoku", { exact: true }),
  ).toBeVisible();
  const form = await createPerson(page);
  await form.getByLabel("Numer telefonu", { exact: true }).fill("++48 123456789");
  await form
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await expect(form.getByLabel("Numer telefonu", { exact: true })).toHaveAttribute(
    "aria-invalid",
    "true",
  );
  await expect(form.getByLabel("Numer telefonu", { exact: true })).toBeFocused();
  await form.getByLabel("Numer telefonu", { exact: true }).fill("+48 123 456 789");
  await form.getByLabel(/E-mail/).fill("zofia@example.com");
  await form.getByRole("checkbox", { name: "B", exact: true }).check();
  await page.route("**/api/v1/drivers", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: { code: "UNAVAILABLE" } }),
    }),
  );
  await form
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await expect(form.getByRole("alert")).toBeVisible();
  await expect(form.getByLabel("Nazwisko", { exact: true })).toHaveValue(
    "Żółć",
  );
  await page.unroute("**/api/v1/drivers");
  await form
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByText("Dane kierowcy zostały zapisane.", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("heading", { name: "Zofia Żółć", exact: true }),
  ).toBeFocused();
  await dialog
    .getByRole("button", { name: "Zamknij panel kierowcy", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Dodaj kierowcę", exact: true }),
  ).toBeFocused();
  const duplicate = await createPerson(page);
  await duplicate
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await expect(
    duplicate.getByLabel("Identyfikator kierowcy", { exact: true }),
  ).toHaveAttribute("aria-invalid", "true");
  await expect(duplicate.getByLabel("Imię", { exact: true })).toHaveValue(
    "Zofia",
  );
  await duplicate
    .getByRole("button", { name: "Anuluj dane kierowcy", exact: true })
    .click();
  await page.reload();
  await page.getByRole("button", { name: "Zofia Żółć", exact: true }).click();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("link", { name: "zofia@example.com", exact: true }),
  ).toBeVisible();
});

test("drivers: conflict preserves draft, unsaved Escape and focus return", async ({
  page,
}) => {
  fixture("drivers-case");
  await login(page);
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("button", { name: "Edytuj kierowcę", exact: true })
    .click();
  const form = dialog.getByRole("form", {
    name: "Edycja kierowcy",
    exact: true,
  });
  await form.getByLabel("Nazwisko", { exact: true }).fill("Mój szkic");
  const list = await (
    await page.request.post("/api/v1/drivers/search", {
      headers: origin,
      data: { q: "SYN-DIR-00" },
    })
  ).json();
  const person = list.items[0];
  expect(
    (
      await page.request.patch(`/api/v1/drivers/${person.id}`, {
        headers: origin,
        data: { version: person.version, last_name: "Równolegle" },
      })
    ).ok(),
  ).toBeTruthy();
  await form
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await expect(
    form.getByRole("region", { name: "Konflikt danych kierowcy" }),
  ).toBeVisible();
  await expect(form.getByLabel("Nazwisko", { exact: true })).toHaveValue(
    "Mój szkic",
  );
  page.once("dialog", (prompt) => prompt.dismiss());
  await page.keyboard.press("Escape");
  await expect(form.getByLabel("Nazwisko", { exact: true })).toHaveValue(
    "Mój szkic",
  );
  await form
    .getByRole("button", { name: "Sprawdź bieżące dane kierowcy", exact: true })
    .click();
  await expect(
    form.getByText("Anna Równolegle", { exact: false }).first(),
  ).toBeVisible();
  await form
    .getByRole("button", { name: "Kontynuuj z moim formularzem", exact: true })
    .click();
  await form
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", { name: "Anna Mój szkic", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Anna Mój szkic", exact: true }),
  ).toBeFocused();
});

test("drivers: full many-vehicle count, assignment pages, close history, add and deactivate", async ({
  page,
}) => {
  fixture("drivers-case");
  await login(page);
  await page
    .getByRole("button", {
      name: "+19 poj. — pozostałe pojazdy: Anna Test00",
      exact: true,
    })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByText("Bieżące przypisania: 20.", { exact: false }),
  ).toBeVisible();
  await expect(dialog.locator(".driver-assignment-list li")).toHaveCount(10);
  await dialog
    .getByRole("button", {
      name: "Następna strona: Przypisania kierowcy",
      exact: true,
    })
    .click();
  await expect(
    dialog.getByRole("navigation", { name: "Strony: Przypisania kierowcy" }),
  ).toContainText("11–20 z 20");
  await dialog
    .getByRole("button", { name: "Zakończ przypisanie", exact: true })
    .first()
    .click();
  await expect(
    dialog.getByText("Zakończono przypisanie. Historia została zachowana.", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    dialog.getByText("Bieżące przypisania: 19.", { exact: false }),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Historia", exact: true })
    .click();
  await expect(dialog.locator(".driver-assignment-list li")).toHaveCount(1);
  const closedName = await dialog
    .locator(".driver-assignment-list li strong")
    .textContent();
  await dialog
    .getByRole("button", { name: "Przypisz pojazd", exact: true })
    .click();
  await dialog.getByRole("radio", { name: closedName!, exact: true }).check();
  await dialog
    .getByRole("button", { name: "Zapisz przypisanie", exact: true })
    .click();
  await expect(
    dialog.getByText("Pojazd został przypisany.", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByText("Bieżące przypisania: 20.", { exact: false }),
  ).toBeVisible();
  await dialog.getByRole("tab", { name: "Dane kierowcy", exact: true }).click();
  await dialog
    .getByRole("button", { name: "Edytuj kierowcę", exact: true })
    .click();
  await dialog
    .getByRole("checkbox", { name: "Kierowca aktywny", exact: true })
    .uncheck();
  await dialog
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await dialog.getByRole("tab", { name: /Pojazdy/ }).click();
  await expect(
    dialog.getByText("Bieżące przypisania: 0.", { exact: false }),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Historia", exact: true })
    .click();
  await expect(
    dialog.getByRole("navigation", { name: "Strony: Przypisania kierowcy" }),
  ).toContainText("z 21");
});

test("drivers: closing a profile preserves focus on the next filter", async ({ page }) => {
  fixture("drivers-case");
  await login(page, "viewer");
  const search = page.getByRole("searchbox", { name: "Szukaj kierowcy", exact: true });
  await search.fill("Pojazd E2E");
  await expect(page.getByRole("navigation", { name: "Strony: Kierowcy" })).toContainText("1–2 z 2");
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  await expect(page.getByRole("dialog").getByRole("heading", { name: "Anna Test00", exact: true })).toBeFocused();
  // A delayed frame must not move focus after the user starts another action.
  await pauseBrowserClock(page);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await search.fill("");
  await expect(search).toBeFocused();
  await page.clock.runFor(1000);
  await expect(search).toBeFocused();
  await expect(search).toHaveValue("");
  await expect(page.getByRole("navigation", { name: "Strony: Kierowcy" })).toContainText("1–25 z 26");
});

test("drivers: an offline mount reports the pause and recovers online", async ({ page }) => {
  fixture("drivers-case");
  await login(page, "viewer");
  const directory = page.getByRole("region", { name: "Kartoteka kierowców", exact: true });
  await expect(directory.getByRole("navigation", { name: "Strony: Kierowcy" })).toContainText("1–25 z 26");
  let requests = 0;
  page.on("request", request => {
    if (new URL(request.url()).pathname === "/api/v1/drivers/search") requests++;
  });
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "onLine", { configurable: true, value: false });
  });
  await page.reload();
  await expect(directory.getByRole("alert")).toContainText("Brak połączenia z siecią");
  await expect(directory).toHaveAttribute("aria-busy", "false");
  await expect(directory.getByText("Pobieranie kierowców…", { exact: true })).toHaveCount(0);
  expect(requests).toBe(0);
  await page.screenshot({ path: test.info().outputPath("drivers-offline-mount.png"), fullPage: true });
  await page.evaluate(() => {
    Object.defineProperty(navigator, "onLine", { configurable: true, value: true });
    window.dispatchEvent(new Event("online"));
  });
  await expect(directory.getByRole("navigation", { name: "Strony: Kierowcy" })).toContainText("1–25 z 26");
  await expect(directory.getByRole("alert")).toHaveCount(0);
  expect(requests).toBeGreaterThan(0);
});

test("drivers: contact and vehicle searches, summary scope, pagination and viewer policy", async ({
  page,
}) => {
  fixture("drivers-case");
  await login(page, "viewer");
  await expect(
    page.getByRole("button", { name: "Dodaj kierowcę", exact: true }),
  ).toBeDisabled();
  await expect(page.getByText(/Dodawanie kierowców i przypisywanie pojazdów wymaga roli/)).toBeVisible();
  await page.getByRole("button", { name: "Dodaj kierowcę", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Brak uprawnień" }).getByRole("alert")).toContainText("Nie masz uprawnień do tej operacji");
  await page.getByRole("button", { name: "Zamknij komunikat" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(
    page.getByRole("navigation", { name: "Strony: Kierowcy" }),
  ).toContainText("1–25 z 26");
  await page
    .getByRole("button", { name: "Następna strona: Kierowcy", exact: true })
    .click();
  await expect(
    page.getByRole("navigation", { name: "Strony: Kierowcy" }),
  ).toContainText("26–26 z 26");
  await page
    .getByRole("searchbox", { name: "Szukaj kierowcy", exact: true })
    .fill("synthetic-dir-00@example.com");
  await expect(
    page.getByRole("navigation", { name: "Strony: Kierowcy" }),
  ).toContainText("1–1 z 1");
  await expect(
    page.getByRole("button", { name: "Anna Test00", exact: true }),
  ).toBeVisible();
  expect(page.url()).not.toContain("example.com");
  await page
    .getByRole("searchbox", { name: "Szukaj kierowcy", exact: true })
    .fill("Pojazd E2E");
  await expect(
    page.getByRole("navigation", { name: "Strony: Kierowcy" }),
  ).toContainText("1–2 z 2");
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: "Edytuj kierowcę", exact: true }),
  ).toHaveAttribute("aria-disabled", "true");
  await page.getByRole("dialog").getByRole("button", { name: "Edytuj kierowcę", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Brak uprawnień" }).getByRole("alert")).toContainText("Nie masz uprawnień do tej operacji");
  await page.getByRole("button", { name: "Zamknij komunikat" }).click();
  await expect(page.getByRole("dialog").getByRole("heading", { name: "Edytuj dane kierowcy" })).toHaveCount(0);
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: "Przypisz pojazd", exact: true }),
  ).toHaveCount(0);
  expect(
    (
      await page.request.post("/api/v1/drivers", {
        headers: origin,
        data: {
          first_name: "Nie",
          last_name: "Wolno",
          identifier: "forbidden",
        },
      })
    ).status(),
  ).toBe(403);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page
    .getByRole("searchbox", { name: "Szukaj kierowcy", exact: true })
    .fill("");
  await expect(page.getByRole("searchbox", { name: "Szukaj kierowcy", exact: true })).toHaveValue("");
  await page
    .getByRole("combobox", { name: "Filtr kategorii kierowców", exact: true })
    .selectOption("missing");
  await page
    .getByRole("combobox", { name: "Aktywność kierowców", exact: true })
    .selectOption("active");
  await expect(
    page.getByRole("navigation", { name: "Strony: Kierowcy" }),
  ).toContainText("1–23 z 23");
  await expect(
    page.getByText("Brak danych nie potwierdza uprawnień.", {
      exact: false,
    }),
  ).toBeVisible();
  const stored = await page.evaluate(() => JSON.stringify(localStorage));
  expect(stored).not.toContain("synthetic-dir-");
});

for (const theme of ["light", "dark"]) {
  test(`drivers: axe, keyboard, list/cards and layout draft isolation ${theme}`, async ({
    page,
  }) => {
    fixture("drivers-case");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await login(page);
    await page.goto("/#settings");
    await page.getByRole("button", {
      name: theme === "dark" ? "Ciemny" : "Jasny",
      exact: true,
    }).click();
    await page.getByRole("button", {
      name: theme === "light" ? "Klasyczny" : "Szkło",
      exact: true,
    }).click();
    await page.goto("/#drivers");
    await expect(
      page.getByRole("button", { name: "Anna Test00", exact: true }),
    ).toBeVisible();
    await axe(page, "driver list");
    const otherPrefs = await page.evaluate(() =>
      localStorage.getItem("fleet-flow.dashboard.v2"),
    );
    await page.getByRole("button", { name: "Kafelki", exact: true }).click();
    const first = page.getByRole("article", {
      name: "Kierowca: Anna Test00",
      exact: true,
    });
    await expect(first).toBeVisible();
    await axe(page, "driver cards");
    await page
      .getByRole("button", { name: "Edytuj układ", exact: true })
      .click();
    await first
      .getByRole("button", {
        name: "Zmień rozmiar kierowcy: Anna Test00",
        exact: true,
      })
      .press("ArrowRight");
    await first.getByRole("button", { name: "Niżej", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Anuluj", exact: true }).click();
    await expect(page.getByRole("article").first()).toHaveAccessibleName(
      "Kierowca: Anna Test00",
    );
    await page
      .getByRole("button", { name: "Edytuj układ", exact: true })
      .click();
    await page
      .getByRole("checkbox", { name: "Aktywni kierowcy", exact: true })
      .uncheck();
    await first.getByRole("button", { name: "Niżej", exact: true }).click();
    await page
      .getByRole("button", { name: "Zapisz układ", exact: true })
      .click();
    await expect(page.getByRole("article").first()).toHaveAccessibleName(
      "Kierowca: Bartosz Test01",
    );
    await page.reload();
    await page
      .getByRole("combobox", { name: "Kolejność kierowców", exact: true })
      .selectOption("custom");
    await expect(page.getByRole("article").first()).toHaveAccessibleName(
      "Kierowca: Bartosz Test01",
    );
    expect(
      await page.evaluate(() =>
        localStorage.getItem("fleet-flow.dashboard.v2"),
      ),
    ).toBe(otherPrefs);
    const open = page.getByRole("button", { name: "Anna Test00", exact: true });
    await open.focus();
    await open.press("Enter");
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await axe(page, "driver profile");
    await dialog
      .getByRole("button", { name: "Zamknij panel kierowcy", exact: true })
      .focus();
    await page.keyboard.press("Shift+Tab");
    expect(
      await page.evaluate(() =>
        Boolean(
          document
            .querySelector("dialog[open]")
            ?.contains(document.activeElement),
        ),
      ),
    ).toBeTruthy();
    await page.keyboard.press("Escape");
    await expect(open).toBeFocused();
    await page.screenshot({
      path: test.info().outputPath(`drivers-${theme}.png`),
    });
  });
}

test("drivers: selected resize, hide-all recovery and account/session isolation", async ({
  page,
}) => {
  fixture("drivers-case");
  await login(page);
  await page.getByRole("button", { name: "Kafelki", exact: true }).click();
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  const first = page.getByRole("article", {
    name: "Kierowca: Anna Test00",
    exact: true,
  });
  const other = page.getByRole("article", {
    name: "Kierowca: Bartosz Test01",
    exact: true,
  });
  await first
    .getByRole("button", {
      name: "Rozmiar kafelka kierowcy: Anna Test00",
      exact: true,
    })
    .click();
  const width = page.getByRole("slider", {
    name: "Szerokość kafelka kierowcy",
    exact: true,
  });
  await expect(width).toBeFocused();
  await width.press("ArrowRight");
  await expect(first).toHaveAttribute("style", /width: 330px/);
  await expect(other).toHaveAttribute("style", /width: 320px/);
  if (test.info().project.name === "desktop") {
    const handle = first.getByRole("button", {
      name: "Zmień rozmiar kierowcy: Anna Test00",
      exact: true,
    });
    await handle.scrollIntoViewIfNeeded();
    const box = await handle.boundingBox();
    if (!box) throw new Error("Missing driver resize handle");
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 + 40, box.y + box.height / 2, {
      steps: 4,
    });
    await page.mouse.up();
    await expect(first).toHaveAttribute("style", /width: 370px/);
  }
  await expect(page.getByRole("dialog")).toHaveCount(0);
  for (const name of [
    "Aktywni kierowcy",
    "Bez pojazdu",
    "Brak wpisanych kategorii",
    "Przypisania do sprawdzenia",
  ])
    await page.getByRole("checkbox", { name, exact: true }).uncheck();
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await expect(
    page.getByText("Moduły przeglądu są ukryte.", { exact: false }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("Moduły przeglądu są ukryte.", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  await page
    .getByRole("button", { name: "Przywróć układ tego widoku", exact: true })
    .click();
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await expect(
    page.getByRole("region", { name: "Aktywni kierowcy", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Kafelki", exact: true }).click();
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  await page
    .getByRole("button", { name: "Edytuj kierowcę", exact: true })
    .click();
  await page
    .getByRole("form", { name: "Edycja kierowcy", exact: true })
    .getByLabel("Nazwisko", { exact: true })
    .fill("Prywatny szkic");
  expect(
    (await page.request.post("/api/v1/auth/logout", { headers: origin })).ok(),
  ).toBeTruthy();
  await page
    .getByRole("button", { name: "Zapisz kierowcę", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Zaloguj się", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await login(page, "viewer");
  await expect(
    page.getByRole("button", { name: "Lista", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(
    "Prywatny szkic",
  );
});


test("SCRUM-186: create a driver, assign a vehicle and retain it after reload", async ({ page }) => {
  await login(page);
  const form = await createPerson(page, "SYN-UI-186");
  await form.getByRole("button", { name: "Zapisz kierowcę", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Dane kierowcy zostały zapisane.", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Przejdź do przypisania pojazdu", exact: true }).click();
  await expect(dialog.getByLabel("Znajdź pojazd do przypisania", { exact: true })).toBeFocused();
  await dialog.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await dialog.getByRole("button", { name: "Zapisz przypisanie", exact: true }).click();
  await expect(dialog.getByText("Pojazd został przypisany.", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Zamknij panel kierowcy", exact: true }).click();
  await page.reload();
  const row = page.getByRole("row").filter({ hasText: "Zofia Żółć" });
  await expect(row).toContainText("Pojazd E2E");
  await row.getByRole("button", { name: "Pojazdy", exact: true }).click();
  await expect(dialog.getByText("Bieżące przypisania: 1.", { exact: false })).toBeVisible();
  await dialog.getByRole("button", { name: "Zakończ przypisanie", exact: true }).click();
  await expect(dialog.getByText("Zakończono przypisanie. Historia została zachowana.", { exact: true })).toBeVisible();
});

test("SCRUM-209: centered profile, required international phone and durable driver photo", async ({ page }) => {
  await login(page);
  const form = await createPerson(page, "SYN-209-PHOTO");
  await expect(form.getByLabel("Prefiks kraju", { exact: true })).toHaveValue("+48");
  await form.getByLabel("Numer telefonu", { exact: true }).fill("");
  await form.getByRole("button", { name: "Zapisz kierowcę", exact: true }).click();
  await expect(form.getByLabel("Numer telefonu", { exact: true })).toHaveAttribute("aria-invalid", "true");
  await form.getByLabel("Prefiks kraju", { exact: true }).fill("+44");
  await form.getByLabel("Numer telefonu", { exact: true }).fill("1234567890");
  await expect(form.getByLabel("Numer telefonu", { exact: true })).toHaveValue("123 456 789 0");
  await form.getByRole("button", { name: "Zapisz kierowcę", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Zofia Żółć", exact: true });
  await expect(dialog.getByRole("link", { name: "+44 123 456 789 0", exact: true })).toHaveAttribute("href", "tel:+441234567890");
  const bounds = await dialog.boundingBox();
  const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
  expect(Math.abs(bounds!.x + bounds!.width / 2 - clientWidth / 2)).toBeLessThan(16);
  expect(bounds!.width).toBeLessThan(page.viewportSize()!.width);
  const png = await page.evaluate(() => {
    const canvas = document.createElement("canvas"); canvas.width = 80; canvas.height = 100;
    const ctx = canvas.getContext("2d")!; ctx.fillStyle = "#467698"; ctx.fillRect(0, 0, 80, 100);
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await dialog.getByLabel("Plik zdjęcia kierowcy", { exact: true }).setInputFiles({ name: "synthetic.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
  await expect(dialog.getByText("Zdjęcie kierowcy zostało zapisane.", { exact: true })).toBeVisible();
  await expect(dialog.locator(".driver-photo img")).toBeVisible();
  await axe(page, "centered driver profile with photo");
  await dialog.locator(".driver-panel-content").evaluate(node => { node.scrollTop = 0; });
  await page.screenshot({ path: test.info().outputPath("driver-profile-centered.png") });
  await dialog.getByRole("button", { name: "Zamknij panel kierowcy", exact: true }).click();
  await page.reload();
  await page.getByRole("button", { name: "Zofia Żółć", exact: true }).click();
  await expect(dialog.locator(".driver-photo img")).toBeVisible();
  await expect(dialog.getByRole("link", { name: "+44 123 456 789 0", exact: true })).toBeVisible();
  page.once("dialog", prompt => prompt.accept());
  await dialog.getByRole("button", { name: "Usuń zdjęcie", exact: true }).click();
  await expect(dialog.getByText("Zdjęcie kierowcy zostało usunięte.", { exact: true })).toBeVisible();
  await expect(dialog.locator(".driver-photo img")).toHaveCount(0);
});

test("review: permission dialog isolates keyboard events from the driver profile", async ({ page }) => {
  fixture("drivers-case");
  await login(page, "viewer");
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  const profile = page.getByRole("dialog", { name: "Anna Test00", exact: true });
  const edit = profile.getByRole("button", { name: "Edytuj kierowcę", exact: true });
  await edit.focus();
  await edit.press("Enter");
  const notice = page.getByRole("dialog", { name: "Brak uprawnień", exact: true });
  const close = notice.getByRole("button", { name: "Zamknij komunikat", exact: true });
  await expect(close).toBeFocused();
  await close.press("Tab");
  await expect(close).toBeFocused();
  await close.press("Shift+Tab");
  await expect(close).toBeFocused();
  await close.press("Escape");
  await expect(notice).not.toBeVisible();
  await expect(profile).toBeVisible();
  await expect(edit).toBeFocused();
  await expect(profile.getByRole("tab", { name: "Dane kierowcy", exact: true })).toHaveAttribute("aria-selected", "true");
  await edit.press("Enter");
  await expect(notice).toBeVisible();
  await page.mouse.click(3, 80);
  await expect(notice).toBeHidden();
  await expect(profile).toBeVisible();
  await expect(edit).toBeFocused();
});

test("review: photo upload blocks view changes and retains a safe error reference", async ({ page }) => {
  fixture("drivers-case");
  await login(page);
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  const profile = page.getByRole("dialog", { name: "Anna Test00", exact: true });
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/v1/drivers/*/photo", async route => {
    await pending;
    await route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: { code: "UNKNOWN", message: "Internal implementation detail", correlation_id: "review-photo-123" } }) });
  });
  await profile.getByLabel("Plik zdjęcia kierowcy", { exact: true }).setInputFiles({ name: "synthetic.png", mimeType: "image/png", buffer: Buffer.from("synthetic upload") });
  const edit = profile.getByRole("button", { name: "Edytuj kierowcę", exact: true });
  await expect(edit).toBeDisabled();
  await expect(profile.getByRole("button", { name: "Przejdź do przypisania pojazdu", exact: true })).toBeDisabled();
  await expect(profile.getByRole("tab", { name: /Pojazdy/ })).toBeDisabled();
  release();
  await expect(profile.getByRole("alert")).toContainText("Nie zapisano zdjęcia. Spróbuj ponownie.");
  await expect(profile.getByRole("alert")).toContainText("review-photo-123");
  await expect(profile.getByRole("alert")).not.toContainText("Internal implementation detail");
  await expect(edit).toBeEnabled();
  await edit.click();
  const tabs = profile.getByRole("tab");
  for (const tab of await tabs.all()) {
    const id = await tab.getAttribute("aria-controls");
    await expect(profile.locator(`[id="${id}"]`)).toHaveCount(1);
  }
  await axe(page, "editing driver tab panels");
});

test("SCRUM-225: driver tabs slide without underlines and keep keyboard focus with reduced motion", async ({ page }) => {
  fixture("drivers-case");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await login(page);
  await page.getByRole("button", { name: "Anna Test00", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const tabs = dialog.getByRole("tablist", { name: "Profil kierowcy" });
  const data = tabs.getByRole("tab", { name: "Dane kierowcy" });
  const cars = tabs.getByRole("tab", { name: /Pojazdy/ });
  const panel = dialog.getByRole("tabpanel");
  const thumb = (property: string) => tabs.evaluate((element, key) =>
    getComputedStyle(element, "::before").getPropertyValue(key), property);

  await expect(dialog).toHaveCSS("animation-name", "ff-dialog");
  await expect(panel).toHaveCSS("animation-name", "ff-profile-panel");
  await expect(data).toHaveCSS("box-shadow", "none");
  await expect(dialog.locator(".driver-profile-fields > div").first()).toHaveCSS("border-bottom-width", "0px");
  expect(await thumb("transition-property")).toBe("translate");
  await data.press("ArrowRight");
  await expect(cars).toBeFocused();
  await expect(cars).toHaveAttribute("aria-selected", "true");
  await expect(cars).toHaveCSS("box-shadow", "none");
  await expect.poll(() => thumb("translate")).toBe("100%");
  await cars.press("ArrowLeft");
  await expect(data).toBeFocused();
  await expect(data).toHaveAttribute("aria-selected", "true");

  await page.emulateMedia({ reducedMotion: "reduce" });
  await data.press("End");
  await expect(cars).toBeFocused();
  await expect(dialog).toHaveCSS("animation-name", "none");
  await expect(panel).toHaveCSS("animation-name", "none");
  expect(await thumb("transition-duration")).toBe("0s");
  expect(await thumb("translate")).toBe("100%");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});
