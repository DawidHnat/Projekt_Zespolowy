import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { test, expect } from "@playwright/test";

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

for (const theme of ["light", "dark"])
  for (const material of ["solid", "glass"]) {
    test(`login presentation ${theme} ${material}`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto("/");
      const submit = page.getByRole("button", {
        name: "Zaloguj się",
        exact: true,
      });
      await expect(submit).toBeVisible();
      await page.evaluate(
        ({ theme, material }) => {
          document.documentElement.dataset.theme = theme;
          document.documentElement.dataset.material = material;
        },
        { theme, material },
      );
      expect(
        (await page.request.get("/images/login-route-map.png")).status(),
      ).toBe(200);
      await submit.focus();
      await expect(submit).toBeFocused();
      await expect(submit).toHaveCSS("outline-style", "solid");
      await expect(submit).toHaveCSS("background-image", "none");
      expect(
        (
          await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
            .analyze()
        ).violations,
      ).toEqual([]);
      await page
        .getByRole("heading", { name: "Zaloguj się", exact: true })
        .click();
      await page.screenshot({
        path: test.info().outputPath(`login-${theme}-${material}.png`),
      });
      for (const viewport of [
        { width: 320, height: 400 },
        { width: 568, height: 320 },
      ]) {
        await page.setViewportSize(viewport);
        expect(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        ).toBe(true);
        const field = await page
          .getByLabel("Login", { exact: true })
          .boundingBox();
        expect(field!.y + field!.height).toBeLessThan(viewport.height);
      }
      await page.emulateMedia({ forcedColors: "active" });
      expect(
        await page
          .locator(".login-page-composed")
          .evaluate((el) => getComputedStyle(el, "::before").display),
      ).toBe("none");
      await expect(submit).toHaveCSS("border-top-style", "solid");
    });
  }

test("login action retains pending, error and password-recovery states", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Login", { exact: true }).fill("synthetic-no-account");
  await page
    .getByLabel("Hasło", { exact: true })
    .fill("synthetic-invalid-password");
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/auth/login", async (route) => {
    await pending;
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "AUTH_INVALID_CREDENTIALS",
          message: "Nieprawidłowy login lub hasło",
        },
      }),
    });
  });
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Proszę czekać…", exact: true }),
  ).toBeDisabled();
  release();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByLabel("Hasło", { exact: true })).toHaveValue("");
  await expect(
    page.getByRole("button", { name: "Zaloguj się", exact: true }),
  ).toBeEnabled();
  await page
    .getByRole("button", { name: "Nie pamiętam hasła", exact: true })
    .click();
  await page.route("**/auth/password/request", (route) =>
    route.fulfill({ status: 202, contentType: "application/json", body: "{}" }),
  );
  await page.getByRole("button", { name: "Wyślij link", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Jeśli konto");
  await page
    .getByRole("button", { name: "Wróć do logowania", exact: true })
    .click();
  await expect(page.getByLabel("Hasło", { exact: true })).toBeVisible();
});

test("login action opens the actual synthetic fleet session", async ({
  page,
}) => {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill("e2e-editor");
  await page
    .getByLabel("Hasło", { exact: true })
    .fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: /^Pojazdy\.?$/, level: 1 }),
  ).toBeVisible();
});
