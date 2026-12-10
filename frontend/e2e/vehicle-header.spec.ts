import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";

const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
async function geometry(page: Page) {
  await expect(page.getByRole("region", { name: "Kafelki pojazdów", exact: true }))
    .toHaveAttribute("aria-busy", "false");
  return page.evaluate(() => {
    const rect = (selector: string) => {
      const r = document.querySelector(selector)!.getBoundingClientRect();
      return { x: r.x, y: r.y, width: r.width, height: r.height };
    };
    return {
      header: rect(".vehicles-page-heading"),
      grid: rect(".vehicle-gallery-grid"),
      scroll:
        document.querySelector(".main-scroll")?.scrollTop ?? window.scrollY,
    };
  });
}
async function stable(
  page: Page,
  before: Awaited<ReturnType<typeof geometry>>,
) {
  const after = await geometry(page);
  for (const key of ["header", "grid"] as const) {
    // Card sizes may change deliberately; only the start of the grid must stay put.
    for (const axis of key === "header"
      ? (["x", "y", "width", "height"] as const)
      : (["x", "y"] as const))
      expect(
        Math.abs(after[key][axis] - before[key][axis]),
        `${key}.${axis}`,
      ).toBeLessThanOrEqual(1);
  }
  expect(after.scroll).toBe(before.scroll);
}

test.beforeEach(async ({ page }) => {
  execFileSync(
    process.env.E2E_PYTHON || "python3",
    ["tests/e2e_server.py", "reset-case"],
    {
      cwd: "../backend",
      env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
      stdio: "pipe",
    },
  );
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "127.0.0.1"
      ? route.continue()
      : route.abort(),
  );
});

for (const width of [360, 390, 768, 1280, 1440]) {
  for (const theme of ["light", "dark"]) {
    test(`SCRUM-173: stable editing, scope, reset, cancel and save at ${width}px ${theme}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/#vehicles");
      await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
      await page
        .getByLabel("Hasło", { exact: true })
        .fill("synthetic-e2e-password");
      await button(page, "Zaloguj się").click();
      await expect(
        page.getByRole("article", { name: "Kafelek Pojazd E2E", exact: true }),
      ).toBeVisible();
      await expect(button(page, "Edytuj układ")).toBeEnabled();
      await page.evaluate(async () => {
        await document.fonts.ready;
      });
      for (const material of ["solid", "glass"]) {
        await page.evaluate(
          ({ theme, material }) => {
            document.documentElement.dataset.theme = theme;
            document.documentElement.dataset.material = material;
            document
              .querySelector(".app-shell")!
              .setAttribute("data-background", "true");
          },
          { theme, material },
        );
        const before = await geometry(page);
        if (width >= 1280) {
          const tops = await page
            .locator(
              ".vehicle-gallery-toolbar .fleet-search, .vehicle-gallery-toolbar .fleet-filters > select, .vehicle-sort",
            )
            .evaluateAll((nodes) =>
              nodes.map((n) => n.getBoundingClientRect().top),
            );
          expect(Math.max(...tops) - Math.min(...tops)).toBeLessThanOrEqual(2);
        }
        await button(page, "Edytuj układ").press("Enter");
        await expect(button(page, "Opcje kafelków")).toBeFocused();
        await stable(page, before);
        await button(page, "Opcje kafelków").press("Enter");
        const dialog = page.getByRole("dialog", {
          name: "Opcje kafelków",
          exact: true,
        });
        await expect(dialog).toBeVisible();
        await dialog
          .getByRole("button", { name: "Wszystkie pojazdy", exact: true })
          .click();
        await dialog
          .getByRole("button", { name: "Zaznacz widoczne", exact: true })
          .click();
        await dialog
          .getByRole("button", { name: "Wyczyść wybór", exact: true })
          .click();
        await expect(
          dialog.getByRole("combobox", {
            name: "Rozmiar kafelków",
            exact: true,
          }),
        ).toBeDisabled();
        const bounds = (await dialog.boundingBox())!;
        expect(bounds.x).toBeGreaterThanOrEqual(0);
        expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
        await page.keyboard.press("Escape");
        await expect(dialog).not.toBeVisible();
        await expect(button(page, "Opcje kafelków")).toBeFocused();
        await stable(page, before);
        await button(page, "Przywróć układ tego widoku").click();
        await stable(page, before);
        await button(page, "Anuluj").click();
        await expect(button(page, "Edytuj układ")).toBeFocused();
        await stable(page, before);
        await button(page, "Edytuj układ").click();
        await button(page, "Zapisz układ").click();
        await expect(button(page, "Edytuj układ")).toBeVisible();
        await stable(page, before);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth),
        ).toBeLessThanOrEqual(width);
        if (
          theme === "light" &&
          material === "solid" &&
          [390, 1440].includes(width)
        ) {
          await button(page, "Edytuj układ").click();
          await page.screenshot({
            path: test.info().outputPath(`vehicles-${width}-editing.png`),
          });
          await button(page, "Anuluj").click();
        }
      }
    });
  }
}

test("SCRUM-173: failed layout save preserves the draft and retry writes that draft", async ({
  page,
}) => {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page
    .getByLabel("Hasło", { exact: true })
    .fill("synthetic-e2e-password");
  await button(page, "Zaloguj się").click();
  await expect(button(page, "Edytuj układ")).toBeEnabled();
  await button(page, "Edytuj układ").click();
  await button(page, "Opcje kafelków").click();
  const dialog = page.getByRole("dialog", {
    name: "Opcje kafelków",
    exact: true,
  });
  await dialog
    .getByRole("button", { name: "Wszystkie pojazdy", exact: true })
    .click();
  await dialog
    .getByRole("combobox", { name: "Rozmiar kafelków", exact: true })
    .selectOption("Duże");
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  const before = await geometry(page);
  let fail = true;
  await page.route("**/api/v1/preferences/vehicles", (route) => {
    if (fail && route.request().method() === "PUT") {
      fail = false;
      return route.fulfill({
        status: 503,
        json: { detail: "synthetic failure" },
      });
    }
    return route.continue();
  });
  await button(page, "Zapisz układ").click();
  await expect(
    page.locator(".vehicle-layout-feedback [role=alert]"),
  ).toBeVisible();
  await expect(page.locator(".preference-progress[data-completed]")).toHaveCount(0);
  await expect(button(page, "Opcje kafelków")).toBeEnabled();
  await stable(page, before);
  await button(page, "Ponów zapis").click();
  await expect(button(page, "Edytuj układ")).toBeVisible();
  const response = await page.request.get("/api/v1/preferences/vehicles");
  expect((await response.json()).value.layout.defaultSize).toEqual({
    width: 480,
    height: 500,
  });
  await stable(page, before);
});

test("SCRUM-173/188: custom order keeps geometry stable while editing sizes", async ({ page }) => {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await button(page, "Zaloguj się").click();
  const sort = page.getByRole("combobox", { name: "Sortowanie pojazdów", exact: true });
  await sort.selectOption("custom");
  await expect.poll(async () =>
    (await (await page.request.get("/api/v1/preferences/vehicles")).json()).value?.sort,
  ).toBe("custom");
  await expect(button(page, "Przenieś: Pojazd E2E")).toBeVisible();
  await page.evaluate(async () => { await document.fonts.ready; });
  for (const width of [360, 390, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    const before = await geometry(page);
    await button(page, "Edytuj układ").click();
    await expect(button(page, "Przenieś: Pojazd E2E")).toHaveCount(0);
    await stable(page, before);
    await button(page, "Opcje kafelków").click();
    const dialog = page.getByRole("dialog", { name: "Opcje kafelków", exact: true });
    await dialog.getByRole("button", { name: "Wszystkie pojazdy", exact: true }).click();
    await page.keyboard.press("Escape");
    await stable(page, before);
    await button(page, "Przywróć układ tego widoku").click();
    await stable(page, before);
    await button(page, "Anuluj").click();
    await expect(button(page, "Przenieś: Pojazd E2E")).toBeVisible();
    await stable(page, before);
    await button(page, "Edytuj układ").click();
    await button(page, "Zapisz układ").click();
    await expect(button(page, "Edytuj układ")).toBeVisible();
    await expect(sort).toHaveValue("custom");
    await stable(page, before);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});


test("SCRUM-201: layout actions have labels and saving feedback stays visible", async ({ page }) => {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await button(page, "Zaloguj się").click();
  await expect(button(page, "Edytuj układ")).toBeEnabled();
  await button(page, "Edytuj układ").click();
  await expect(button(page, "Anuluj")).toHaveText("Anuluj");
  await expect(button(page, "Zapisz układ")).toHaveText("Zapisz układ");
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/v1/preferences/vehicles", async route => {
    if (route.request().method() === "PUT") await gate;
    await route.fallback();
  });
  try {
    await button(page, "Zapisz układ").click();
    const notice = page.getByRole("status").filter({ hasText: "Zapisywanie ustawień…" });
    await expect(notice).toBeVisible();
    await expect(notice).toContainText("Pojazdy");
    for (const theme of ["light", "dark"]) {
      for (const material of ["solid", "glass"]) {
        await page.evaluate(({ theme, material }) => {
          document.documentElement.dataset.theme = theme;
          document.documentElement.dataset.material = material;
        }, { theme, material });
        const box = (await notice.boundingBox())!;
        expect(box.width).toBeGreaterThan(250);
        expect(box.height).toBeGreaterThan(60);
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
        expect(box.y + box.height).toBeLessThanOrEqual(page.viewportSize()!.height);
        const colors = await notice.evaluate(el => {
          const css = getComputedStyle(el);
          return { color: css.color, background: css.backgroundColor, clip: css.clipPath };
        });
        expect(colors.color).not.toBe(colors.background);
        expect(colors.background).not.toBe("rgba(0, 0, 0, 0)");
        expect(colors.clip).toBe("none");
        await page.screenshot({path: test.info().outputPath(`saving-${theme}-${material}.png`)});
      }
    }
  } finally { release(); }
  await expect(button(page, "Edytuj układ")).toBeVisible();
  await expect(page.locator(".preference-progress")).toContainText("Ustawienia zapisane");
  await expect(page.locator(".preference-progress")).toHaveCount(0);
});
