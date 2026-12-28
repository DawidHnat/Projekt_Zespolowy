import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";
import { pauseBrowserClock } from "./fixtures/browser-clock";

// PIN probes never produce automatic screenshots. Non-secret UI captures below are explicit.
test.use({ screenshot: "off" });
const origin = { Origin: "http://127.0.0.1:54173" };
const base = "/api/v1/fuel-cards";
const fields = [
  "identifier",
  "name",
  "operator",
  "last_four",
  "status",
  "kind",
  "expires_on",
  "vehicle_id",
  "archived",
];
function fixture() {
  execFileSync(
    process.env.E2E_PYTHON || "python3",
    ["tests/e2e_server.py", "reset-case"],
    {
      cwd: "../backend",
      env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
      stdio: "pipe",
    },
  );
}
async function login(page: Page, role = "editor") {
  await page.goto("/#fuel-cards");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page
    .getByLabel("Hasło", { exact: true })
    .fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: /^Karty paliwowe\.?$/, level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Odśwież karty", exact: true }),
  ).toBeEnabled();
}
async function openAdvancedFilters(page: Page) {
  const panel = page.locator(".fuel-filter-details");
  if (await panel.count() && !await panel.evaluate(node => (node as HTMLDetailsElement).open))
    await panel.locator("summary").click();
}
async function seed(page: Page, identifier = "SYN-CARD", extra = {}) {
  const result = await page.request.post(base, {
    headers: origin,
    data: {
      request_id: crypto.randomUUID(),
      identifier,
      name: "Syntetyczna karta",
      operator: "MOL",
      last_four: "0012",
      kind: "vehicle",
      status: "active",
      ...extra,
    },
  });
  expect(result.status()).toBe(201);
  return (await result.json()).id as string;
}
async function card(page: Page, id: string) {
  return await (await page.request.get(`${base}/${id}`)).json();
}
async function update(
  page: Page,
  id: string,
  changes: Record<string, unknown>,
) {
  const data = await card(page, id);
  return page.request.put(`${base}/${id}`, {
    headers: origin,
    data: {
      ...Object.fromEntries(fields.map((key) => [key, data[key]])),
      version: data.version,
      request_id: crypto.randomUUID(),
      ...changes,
    },
  });
}
const rows = (page: Page) =>
  page.getByRole("list", { name: "Karty paliwowe", exact: true });
test.beforeEach(async ({ page }) => {
  fixture();
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "127.0.0.1"
      ? route.continue()
      : route.abort(),
  );
});

test("fuel registry creates assigned card with last-four text, expiry and durable history", async ({
  page,
}) => {
  await login(page);
  await page.getByRole("button", { name: "Dodaj kartę", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Wewnętrzny identyfikator", { exact: true })
    .fill("SYN-0012");
  await dialog
    .getByLabel("Ostatnie cztery cyfry", { exact: true })
    .fill("0012");
  const picker = dialog.getByRole("button", { name: "Pojazd karty: Wybierz pojazd" });
  await picker.click();
  const search = dialog.getByRole("searchbox", { name: "Szukaj pojazdu" });
  await search.fill("Pojazd E2E");
  await search.press("Escape");
  await expect(search).toBeHidden();
  await expect(dialog).toBeVisible();
  await picker.click();
  await dialog.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await expect(dialog.getByRole("button", { name: /Pojazd karty: .*TEST E2E/ })).toBeVisible();
  await dialog.getByRole("button", { name: /^Data ważności karty:/ }).click();
  await dialog.locator(".flatpickr-day.today").focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("Enter");
  await dialog
    .getByRole("button", { name: "Zapisz kartę", exact: true })
    .click();
  await expect(
    page.getByText("Zapisano kartę paliwową.", { exact: true }),
  ).toBeVisible();
  await expect(rows(page)).toContainText("•••• 0012");
  await expect(rows(page)).toContainText("Wygasła");
  await page.reload();
  await expect(rows(page)).toContainText("TEST E2E");
  await rows(page)
    .getByRole("button", { name: "Szczegóły karty", exact: true })
    .click();
  await expect(
    dialog.getByRole("region", { name: "Historia przypisań", exact: true }),
  ).toContainText("obecnie");
  await expect(
    dialog.getByRole("button", { name: "Pokaż PIN", exact: true }),
  ).toHaveCount(0);
});

test("fuel errors and version conflict preserve draft; archive keeps assignments and restore stays detached", async ({
  page,
}) => {
  await login(page);
  const id = await seed(page, "SYN-EDIT", {
    vehicle_id: "11111111-1111-4111-8111-111111111111",
  });
  await page.reload();
  await rows(page)
    .getByRole("button", { name: "Edytuj kartę", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  const name = dialog.getByLabel("Nazwa", { exact: true });
  await name.fill("Mój szkic");
  const pattern = "**/fuel-cards/*";
  await page.route(pattern, (route) =>
    route.request().method() === "PUT"
      ? route.fulfill({
          status: 503,
          body: "{}",
          contentType: "application/json",
        })
      : route.continue(),
  );
  await dialog
    .getByRole("button", { name: "Zapisz kartę", exact: true })
    .click();
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(name).toHaveValue("Mój szkic");
  await page.unroute(pattern);
  expect(
    (
      await update(page, id, { name: "Nowsza wersja", status: "blocked" })
    ).status(),
  ).toBe(200);
  await dialog
    .getByRole("button", { name: "Zapisz kartę", exact: true })
    .click();
  await expect(dialog.getByRole("alert")).toContainText(
    "Inna osoba zmieniła kartę",
  );
  await dialog
    .getByRole("button", {
      name: "Odczytaj kartę i zachowaj szkic",
      exact: true,
    })
    .click();
  await expect(dialog.getByRole("status")).toBeVisible();
  await expect(name).toHaveValue("Mój szkic");
  await expect(dialog).toContainText("Nowsza wersja");
  await dialog.getByRole("checkbox", { name: /Archiwum/ }).check();
  await dialog
    .getByRole("button", { name: "Zapisz kartę", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Brak kart w tym widoku", exact: true }),
  ).toBeVisible();
  await openAdvancedFilters(page);
  await page.getByLabel("Archiwum", { exact: true }).selectOption("true");
  await rows(page)
    .getByRole("button", { name: "Edytuj kartę", exact: true })
    .click();
  await dialog.getByRole("checkbox", { name: /Archiwum/ }).uncheck();
  await dialog
    .getByRole("button", { name: "Zapisz kartę", exact: true })
    .click();
  expect((await card(page, id)).vehicle_id).toBeNull();
  const history = await (
    await page.request.get(`${base}/${id}/assignments`)
  ).json();
  expect(history.total).toBe(1);
  expect(history.items[0].ended_at).toBeTruthy();
});

test("fuel personal layout persists per account and profile, cancel and reset do not change card data", async ({
  page,
}) => {
  await login(page);
  await seed(page, "SYN-LAYOUT-A");
  await seed(page, "SYN-LAYOUT-B");
  await page.reload();
  const originalClass = await rows(page).getAttribute("class");
  const options = page.getByRole("button", { name: "Opcje kafelków" });
  const done = page.getByRole("button", { name: "Gotowe", exact: true });
  const first = rows(page).getByRole("listitem").first();
  const originalPosition = await first.boundingBox();
  await page
    .getByRole("button", { name: "Edytuj układ", exact: true })
    .click();
  await expect(page.getByRole("button", { name: "Przenieś: SYN-LAYOUT-A" })).toBeEnabled();
  expect(await first.boundingBox()).toEqual(originalPosition);
  await options.click();
  await page
    .getByRole("combobox", { name: "Widok kart", exact: true })
    .selectOption(originalClass!.includes("tiles") ? "list" : "tiles");
  await done.click();
  await page
    .getByRole("button", { name: "Anuluj", exact: true })
    .click();
  await expect(rows(page)).toHaveClass(originalClass!);
  await page
    .getByRole("button", { name: "Edytuj układ", exact: true })
    .click();
  await options.click();
  await page.getByRole("combobox", { name: "Widok kart", exact: true }).selectOption("tiles");
  await page
    .getByRole("combobox", { name: "Kolumny kart", exact: true })
    .selectOption(test.info().project.name === "mobile" ? "2" : "4");
  await page.getByRole("combobox", { name: "Rozmiar wszystkich kart", exact: true }).selectOption("large");
  await done.click();
  const handle = page.getByRole("button", { name: "Przenieś: SYN-LAYOUT-A" });
  const target = page.getByRole("button", { name: "Przenieś: SYN-LAYOUT-B" });
  await handle.press("ArrowLeft");
  await expect(first).toContainText("SYN-LAYOUT-A");
  await handle.press("ArrowRight");
  await expect(first).toContainText("SYN-LAYOUT-B");
  await handle.dragTo(target);
  await expect(first).toContainText("SYN-LAYOUT-A");
  await page
    .getByRole("button", { name: "Zapisz układ", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Edytuj układ", exact: true }),
  ).toBeEnabled();
  await page.reload();
  const pref = await (
    await page.request.get("/api/v1/preferences/fuel-cards")
  ).json();
  const profile = test.info().project.name === "mobile" ? "compact" : "desktop";
  const other = profile === "compact" ? "desktop" : "compact";
  expect(pref.value[profile].view).toBe("tiles");
  expect(pref.value[profile].defaultSize).toBe("large");
  expect(pref.value[profile].sizes).toEqual({});
  await expect(first).toContainText("SYN-LAYOUT-A");
  await expect(rows(page).locator('li[data-size="large"]')).toHaveCount(2);
  expect(Object.keys(pref.value[other].sizes)).toHaveLength(0);
  if (test.info().project.name === "mobile")
    await page.setViewportSize({ width: 320, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  if (test.info().project.name === "mobile")
    await page.setViewportSize({ width: 390, height: 844 });
  await page
    .getByRole("button", { name: "Edytuj układ", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Przywróć układ tego widoku", exact: true })
    .click();
  await options.click();
  await expect(
    page.getByRole("combobox", { name: "Rozmiar wszystkich kart", exact: true }),
  ).toHaveValue("medium");
  await done.click();
  await page
    .getByRole("button", { name: "Anuluj", exact: true })
    .click();
  expect(
    await (await page.request.get("/api/v1/preferences/fuel-cards")).json(),
  ).toEqual(pref);
  await page
    .getByRole("button", { name: "Edytuj układ", exact: true })
    .click();
  await options.click();
  await page.getByRole("combobox", { name: "Kolumny kart", exact: true }).selectOption("1");
  await done.click();
  const latest = structuredClone(pref.value);
  latest[other].defaultSize = "small";
  expect(
    (
      await page.request.put("/api/v1/preferences/fuel-cards", {
        headers: origin,
        data: { version: pref.version, value: latest },
      })
    ).status(),
  ).toBe(200);
  await page
    .getByRole("button", { name: "Zapisz układ", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("Szkic pozostał");
  await page
    .getByRole("button", {
      name: "Odczytaj układ i zachowaj szkic",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("button", { name: "Zapisz układ", exact: true }),
  ).toBeEnabled();
  await page
    .getByRole("button", { name: "Zapisz układ", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Edytuj układ", exact: true }),
  ).toBeEnabled();
  const merged = await (
    await page.request.get("/api/v1/preferences/fuel-cards")
  ).json();
  expect(merged.value[profile].columns).toBe(1);
  expect(merged.value[other].defaultSize).toBe("small");
  await page.context().clearCookies();
  await page.reload();
  await login(page, "viewer");
  expect(
    (await (await page.request.get("/api/v1/preferences/fuel-cards")).json())
      .version,
  ).toBe(0);
  await expect(
    page.getByRole("button", { name: "Dodaj kartę", exact: true }),
  ).toHaveCount(0);
  await expect(
    rows(page).getByRole("button", { name: "Edytuj kartę", exact: true }),
  ).toHaveCount(0);
});

test("reordering page two keeps the first page and hidden cards in place", async ({ page }) => {
  await login(page);
  const ids = [];
  for (let i = 0; i < 13; i++) {
    ids.unshift(await seed(page, `SYN-ORDER-${i}`, { operator: i === 1 ? "ORLEN" : "MOL" }));
  }
  await page.reload();
  await expect(rows(page).getByRole("listitem")).toHaveCount(13);
  await openAdvancedFilters(page);
  await page.getByLabel("Operator", { exact: true }).selectOption("MOL");
  await expect(rows(page).getByRole("listitem")).toHaveCount(12);
  await page.getByLabel("Elementów na stronę: Karty paliwowe", { exact: true }).selectOption("10");
  await page.getByRole("button", { name: "Następna strona: Karty paliwowe" }).click();
  const first = rows(page).getByRole("listitem").first();
  await expect(first).toContainText("SYN-ORDER-2");
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  const handle = page.getByRole("button", { name: "Przenieś: SYN-ORDER-0", exact: true });
  await expect(handle).toBeEnabled();
  await handle.press("ArrowUp");
  await expect(first).toContainText("SYN-ORDER-0");
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await expect(page.getByRole("button", { name: "Edytuj układ", exact: true })).toBeVisible();
  const profile = test.info().project.name === "mobile" ? "compact" : "desktop";
  const result = await page.request.get(`${base}?profile=${profile}&sort=custom`);
  [ids[10], ids[12]] = [ids[12], ids[10]];
  expect((await result.json()).items.map((card: {id: string}) => card.id)).toEqual(ids);
  await expect(first).toContainText("SYN-ORDER-0");
});

test("fuel search debounce preserves page until the normalized query changes", async ({
  page,
}) => {
  await login(page);
  for (let i = 0; i < 12; i++) await seed(page, `SYN-PAGE-${i}`);
  await pauseBrowserClock(page);
  await page.reload();
  await page
    .getByLabel("Elementów na stronę: Karty paliwowe", { exact: true })
    .selectOption("10");
  await expect(rows(page).getByRole("listitem")).toHaveCount(10);
  await page
    .getByRole("button", {
      name: "Następna strona: Karty paliwowe",
      exact: true,
    })
    .click();
  await expect(rows(page).getByRole("listitem")).toHaveCount(2);

  const refreshPage = async () => {
    const refresh = page.getByRole("button", {
      name: "Odśwież karty",
      exact: true,
    });
    await expect(refresh).toBeEnabled();
    const response = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === "/api/v1/fuel-cards" &&
        response.request().method() === "GET",
    );
    await refresh.click();
    const result = await response;
    expect(result.status()).toBe(200);
    return new URL(result.url()).searchParams;
  };
  // Cross the startup debounce deadline after choosing page 2. A refresh proves
  // the retained server query, rather than briefly accepting stale DOM rows.
  await page.clock.fastForward(300);
  expect((await refreshPage()).get("page")).toBe("2");
  await expect(rows(page).getByRole("listitem")).toHaveCount(2);
  await page.getByLabel("Szukaj kart", { exact: true }).fill("   ");
  await page.clock.fastForward(300);
  const unchanged = await refreshPage();
  expect(unchanged.get("q")).toBe("");
  expect(unchanged.get("page")).toBe("2");

  const search = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/fuel-cards" &&
      new URL(response.url()).searchParams.get("q") === "SYN-PAGE-0",
  );
  await page.getByLabel("Szukaj kart", { exact: true }).fill(" SYN-PAGE-0 ");
  await page.clock.fastForward(300);
  expect(new URL((await search).url()).searchParams.get("page")).toBe("1");
  await expect(rows(page).getByRole("listitem")).toHaveCount(1);
  await expect(rows(page)).toContainText("SYN-PAGE-0");

  const clear = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/fuel-cards" &&
      new URL(response.url()).searchParams.get("q") === "",
  );
  await page.getByLabel("Szukaj kart", { exact: true }).fill("");
  await page.clock.fastForward(300);
  expect(new URL((await clear).url()).searchParams.get("page")).toBe("1");
  await expect(rows(page).getByRole("listitem")).toHaveCount(10);
});

test("fuel filters and pagination use real full results and preserve missing expiry", async ({
  page,
}) => {
  await login(page);
  for (let i = 0; i < 12; i++)
    await seed(page, `SYN-PAGE-${i}`, {
      operator: i === 0 ? "ORLEN" : "MOL",
      kind: i === 0 ? "canister" : "vehicle",
      status: i === 0 ? "blocked" : "active",
    });
  await page.reload();
  await page
    .getByLabel("Elementów na stronę: Karty paliwowe", { exact: true })
    .selectOption("10");
  await expect(rows(page).getByRole("listitem")).toHaveCount(10);
  await page
    .getByRole("button", {
      name: "Następna strona: Karty paliwowe",
      exact: true,
    })
    .click();
  await expect(rows(page).getByRole("listitem")).toHaveCount(2);
  await openAdvancedFilters(page);
  await page.getByLabel("Operator", { exact: true }).selectOption("ORLEN");
  await expect(rows(page).getByRole("listitem")).toHaveCount(1);
  await expect(rows(page)).toContainText("Brak daty ważności");
  await expect(rows(page)).toContainText("Zablokowana");
  await page.getByLabel("Szukaj kart", { exact: true }).fill("Nieistniejąca");
  await expect(
    page.getByRole("heading", { name: "Brak kart w tym widoku", exact: true }),
  ).toBeVisible();
});

test("fuel history removes the previous page after a failed page change and retries the requested page", async ({ page }) => {
  await login(page);
  const identity = await seed(page, "SYN-HISTORY-RETRY");
  let failSecondPage = true;
  await page.route(`**/fuel-cards/${identity}/assignments?*`, route => {
    const number = Number(new URL(route.request().url()).searchParams.get("page"));
    if (number === 2 && failSecondPage) return route.fulfill({ status: 503,
      json: { error: { code: "UNAVAILABLE", message: "Synthetic unavailable history" } } });
    return route.fulfill({ json: { items: [{ id: crypto.randomUUID(),
      vehicle_id: "11111111-1111-4111-8111-111111111111",
      vehicle_name: `Syntetyczna historia strony ${number}`, license_plate: null,
      started_at: "2026-01-05T09:00:00Z", ended_at: null, author: "Syntetyczny autor" }],
      total: 20, page: number, page_size: 10 } });
  });
  await page.reload();
  await rows(page).getByRole("button", { name: "Szczegóły karty", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const history = dialog.getByRole("region", { name: "Historia przypisań", exact: true });
  await expect(history).toContainText("Syntetyczna historia strony 1");
  await history.getByRole("button", { name: "Następna strona: Przypisania karty", exact: true }).click();
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(history.getByText("Syntetyczna historia strony 1", { exact: true })).toHaveCount(0);
  await expect(history.getByRole("navigation")).toHaveCount(0);
  failSecondPage = false;
  await dialog.getByRole("button", { name: "Ponów odczyt karty", exact: true }).click();
  await expect(history).toContainText("Syntetyczna historia strony 2");
  await expect(history.getByLabel("Strona 2 z 2", { exact: true })).toBeVisible();
  await expect(dialog.getByRole("alert")).toHaveCount(0);
});

test("fuel mobile shows a card before advanced filters and retains their active count", async ({ page }, info) => {
  await login(page);
  await seed(page, "SYN-COMPACT-FILTERS", { operator: "ORLEN" });
  await page.reload();
  const first = rows(page).getByRole("listitem").first();
  await expect(first).toBeVisible();
  const panel = page.locator(".fuel-filter-details");
  if (info.project.name === "mobile") {
    await expect(panel).not.toHaveAttribute("open");
    await expect(first).toBeInViewport();
    expect((await first.boundingBox())!.y).toBeLessThan(page.viewportSize()!.height);
    await panel.locator("summary").focus();
    await page.keyboard.press("Enter");
  }
  await page.getByLabel("Operator", { exact: true }).selectOption("ORLEN");
  await expect(first).toContainText("ORLEN");
  if (info.project.name === "mobile") {
    await expect(panel.locator("summary")).toHaveText("Filtry dodatkowe (1)");
    await panel.locator("summary").click();
    await expect(first).toBeInViewport();
  }
  await page.screenshot({ path: info.outputPath("fuel-compact-filters.png"), fullPage: true });
});

// This test never records a screenshot/trace or asserts a secret value while it is visible.
test.describe("fuel PIN lifecycle", () => {
  test("admin PIN is explicit, audited and clears after timeout/blur/close", async ({
    page,
  }) => {
    await login(page, "admin");
    const id = await seed(page, "SYN-PIN");
    await page.reload();
    await rows(page)
      .getByRole("button", { name: "Szczegóły karty", exact: true })
      .click();
    const dialog = page.getByRole("dialog");
    const input = dialog.getByLabel("Nowy PIN", { exact: true });
    const value = Array.from(crypto.getRandomValues(new Uint8Array(4)), (x) =>
      String(x % 10),
    ).join("");
    try {
      await expect(input).toBeEnabled();
      await input.evaluate((element, value) => {
        const setter = Object.getOwnPropertyDescriptor(
          HTMLInputElement.prototype,
          "value",
        )!.set!;
        setter.call(element, value);
        element.dispatchEvent(new Event("input", { bubbles: true }));
      }, value);
      await dialog
        .getByRole("button", { name: "Zapisz PIN", exact: true })
        .click();
      await expect(
        dialog.getByText("PIN zapisany — domyślnie ukryty.", { exact: true }),
      ).toBeVisible();
      await expect(
        dialog.getByLabel("Ujawniony PIN", { exact: true }),
      ).toHaveCount(0);
      const ordinary = await card(page, id);
      expect(Object.keys(ordinary)).not.toContain("pin");
      expect(Object.keys(ordinary)).not.toContain("pin_ciphertext");
      await dialog
        .getByRole("button", { name: "Pokaż PIN", exact: true })
        .click();
      const output = dialog.getByLabel("Ujawniony PIN", { exact: true });
      await output.waitFor({ state: "visible" });
      const matches = await output.evaluate(
        (element, value) => element.textContent === value,
        value,
      );
      await dialog
        .getByRole("button", { name: "Ukryj PIN", exact: true })
        .click();
      expect(matches).toBe(true);
      await page.clock.install();
      await dialog
        .getByRole("button", { name: "Pokaż PIN", exact: true })
        .click();
      await output.waitFor({ state: "visible" });
      await page.clock.fastForward(21_000);
      await expect(output).toHaveCount(0);
      await dialog
        .getByRole("button", { name: "Pokaż PIN", exact: true })
        .click();
      await output.waitFor({ state: "visible" });
      await page.evaluate(() => window.dispatchEvent(new Event("blur")));
      await expect(output).toHaveCount(0);
      const audit = await (
        await page.request.get(`${base}/${id}/access-log`)
      ).json();
      expect(
        audit.items.some(
          (entry: { action: string }) => entry.action === "pin_revealed",
        ),
      ).toBe(true);
    } finally {
      const hide = dialog.getByRole("button", {
        name: "Ukryj PIN",
        exact: true,
      });
      if (await hide.count()) await hide.click().catch(() => {});
      if (await input.count())
        await input
          .evaluate((el) => {
            (el as HTMLInputElement).value = "";
          })
          .catch(() => {});
    }
    await dialog
      .getByRole("button", { name: "Zamknij szczegóły", exact: true })
      .click();
    await rows(page)
      .getByRole("button", { name: "Szczegóły karty", exact: true })
      .click();
    await expect(
      dialog.getByLabel("Ujawniony PIN", { exact: true }),
    ).toHaveCount(0);
  });
});

for (const theme of ["light", "dark"])
  for (const material of ["solid", "glass"]) {
    test(`fuel register accessibility ${theme} ${material}`, async ({
      page,
    }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await login(page);
      await seed(page, "SYN-ACCESS", {
        name: "Długa nazwa karty ".repeat(8),
        kind: "canister",
      });
      await page.goto("/#settings");
      await page
        .getByRole("button", {
          name: theme === "dark" ? "Ciemny" : "Jasny",
          exact: true,
        })
        .click();
      await page
        .getByRole("button", {
          name: material === "solid" ? "Klasyczny" : "Szkło",
          exact: true,
        })
        .click();
      await page.goto("/#fuel-cards");
      await expect(rows(page).getByRole("listitem")).toHaveCount(1);
      expect(
        (
          await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
            .analyze()
        ).violations,
      ).toEqual([]);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: test.info().outputPath(`fuel-register-${theme}-${material}.png`),
      });
      await rows(page)
        .getByRole("button", { name: "Edytuj kartę", exact: true })
        .click();
      expect(
        (
          await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
            .analyze()
        ).violations,
      ).toEqual([]);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
    });
  }

test("SCRUM-223: global search opens the selected card by name or shared ending", async ({ page }) => {
  await login(page);
  await seed(page, "QA-ALFA", { name: "Karta Alfa" });
  await seed(page, "QA-BETA", { name: "Karta Beta" });
  await page.goto("/#dashboard");
  const input = page.getByRole("searchbox", { name: "Wyszukiwanie globalne" });
  const results = page.getByRole("region", { name: "Wyniki wyszukiwania globalnego" });
  const dialog = page.getByRole("dialog", { name: "Szczegóły karty paliwowej" });
  await input.fill("Alfa");
  await input.fill("0012");
  await expect(results.getByRole("button", { name: /Karta (Alfa|Beta)/ })).toHaveCount(2);
  await results.getByRole("button", { name: /Karta Beta/ }).click();
  await expect(page).toHaveURL(/#fuel-cards$/);
  await expect(dialog).toContainText("QA-BETA");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);

  // The register is already active. The second choice must work without a hash change.
  await input.fill("Alfa");
  await expect(results.getByRole("button", { name: /Karta Alfa/ })).toBeVisible();
  await input.press("Enter");
  await expect(dialog).toContainText("QA-ALFA");
  await expect(dialog).not.toContainText("QA-BETA");
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(rows(page)).toBeVisible();
  await expect(dialog).toHaveCount(0);
});
