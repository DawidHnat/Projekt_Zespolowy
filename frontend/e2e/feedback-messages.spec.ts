import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const accepted = "Przyjęliśmy prośbę o zmianę hasła. Jeśli konto ma przypisany adres e-mail, sprawdź skrzynkę i folder spam.";
const connection = "Nie można połączyć się z serwerem Fleet-Flow. Sprawdź połączenie i spróbuj ponownie.";

async function recovery(page: Page) {
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.route("**/api/v1/auth/me", route => route.fulfill({ status: 401, json: { error: { code: "UNAUTHENTICATED" } } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Nie pamiętam hasła", exact: true }).click();
}

test("SCRUM-174: a neutral confirmation is next to the action for every account type", async ({ page }) => {
  await recovery(page);
  const usernames: string[] = [];
  await page.route("**/api/v1/auth/password/request", route => {
    usernames.push(route.request().postDataJSON().username);
    return route.fulfill({ status: 200, json: { ok: true } });
  });
  for (const username of ["synthetic-with-email", "synthetic-without-email", "synthetic-unknown"]) {
    await page.getByLabel("Login", { exact: true }).fill(username);
    await page.getByLabel("Login", { exact: true }).press("Enter");
    const status = page.locator("#auth-feedback");
    await expect(status).toHaveText(accepted);
    await expect(status).toHaveAttribute("role", "status");
    await expect(status).toHaveAttribute("aria-live", "polite");
    await expect(status).toHaveAttribute("aria-atomic", "true");
    await expect(status.locator(".feedback-message-success")).toBeInViewport();
    const distance = await page.evaluate(() => {
      const action = document.querySelector(".login-submit")!.getBoundingClientRect();
      const message = document.querySelector("#auth-feedback")!.getBoundingClientRect();
      return message.top - action.bottom;
    });
    expect(distance).toBeGreaterThanOrEqual(0);
    expect(distance).toBeLessThanOrEqual(24);
    await expect(page.getByRole("alert")).toHaveCount(0);
  }
  expect(usernames).toEqual(["synthetic-with-email", "synthetic-without-email", "synthetic-unknown"]);
  for (const theme of ["light", "dark"]) {
    await page.evaluate(theme => { document.documentElement.dataset.theme = theme; }, theme);
    expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
    await page.screenshot({ path: test.info().outputPath(`reset-success-${theme}.png`), fullPage: true });
  }
  await page.getByRole("button", { name: "Wróć do logowania", exact: true }).click();
  await expect(page.locator("#auth-feedback")).toBeEmpty();
});

test("SCRUM-174: success is cleared during a pending retry and stays cleared after failure", async ({ page }) => {
  await recovery(page);
  await page.getByLabel("Login", { exact: true }).fill("synthetic-account");
  let release!: () => void;
  let pending: Promise<void> | null = null;
  let response = "success";
  let calls = 0;
  await page.route("**/api/v1/auth/password/request", async route => {
    calls += 1;
    if (pending) await pending;
    if (response === "offline") return route.abort("internetdisconnected");
    if (response === "limited") return route.fulfill({ status: 429, json: { error: { code: "RATE_LIMITED" } } });
    return route.fulfill({ status: 200, json: { ok: true } });
  });
  const send = page.getByRole("button", { name: "Wyślij link", exact: true });
  await send.click();
  await expect(page.locator("#auth-feedback")).toHaveText(accepted);
  response = "offline";
  pending = new Promise<void>(resolve => { release = resolve; });
  await send.click();
  await expect(page.locator("#auth-feedback")).toBeEmpty();
  await expect(page.getByRole("button", { name: "Proszę czekać…", exact: true })).toBeDisabled();
  await expect(page.getByLabel("Login", { exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Wróć do logowania", exact: true })).toBeDisabled();
  expect(calls).toBe(2);
  pending = null;
  release();
  await expect(page.getByRole("alert")).toHaveText(connection);
  await expect(page.locator("#auth-feedback")).toBeEmpty();
  await expect(page.getByLabel("Login", { exact: true })).toHaveValue("synthetic-account");
  await expect(send).toBeEnabled();
  for (const theme of ["light", "dark"]) {
    await page.evaluate(theme => { document.documentElement.dataset.theme = theme; }, theme);
    expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
    await page.screenshot({ path: test.info().outputPath(`reset-error-${theme}.png`), fullPage: true });
  }
  response = "limited";
  await send.click();
  await expect(page.getByRole("alert")).toHaveText("Zbyt wiele prób. Spróbuj ponownie za minutę.");
  await expect(page.locator("#auth-feedback")).toBeEmpty();
  response = "success";
  await send.click();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.locator("#auth-feedback")).toHaveText(accepted);
});

test("SCRUM-174: leaving recovery discards a late response", async ({ page }) => {
  await recovery(page);
  await page.getByLabel("Login", { exact: true }).fill("synthetic-account");
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/v1/auth/password/request", async route => {
    await pending;
    await route.fulfill({ status: 200, json: { ok: true } }).catch(() => undefined);
  });
  await page.getByRole("button", { name: "Wyślij link", exact: true }).click();
  await expect(page.getByRole("button", { name: "Proszę czekać…", exact: true })).toBeDisabled();
  await page.evaluate(() => { window.location.hash = `#reset-password?token=${"A".repeat(43)}`; });
  await expect(page.getByLabel("Nowe hasło", { exact: true })).toBeVisible();
  release();
  await page.getByRole("button", { name: "Wróć", exact: true }).click();
  await expect(page.getByRole("button", { name: "Wyślij link", exact: true })).toBeEnabled();
  await expect(page.locator("#auth-feedback")).toBeEmpty();
});

for (const theme of ["light", "dark"])
  for (const material of ["solid", "glass"]) {
    test(`SCRUM-174: shared messages remain readable ${theme} ${material}`, async ({ page }) => {
      await page.goto("http://127.0.0.1:54174/e2e/fixtures/feedback.html");
      await page.evaluate(({ theme, material }) => {
        document.documentElement.dataset.theme = theme;
        document.documentElement.dataset.material = material;
        document.documentElement.style.setProperty("--accent", "#ffff00");
      }, { theme, material });
      const messages = page.locator(".feedback-message");
      await expect(messages).toHaveCount(4);
      for (const message of await messages.all()) {
        // Full opacity protects contrast on wallpaper; no side becomes a stripe.
        const surface = await message.evaluate(element => {
          const style = getComputedStyle(element);
          return { background: style.backgroundColor, borders: [style.borderTopWidth, style.borderRightWidth, style.borderBottomWidth, style.borderLeftWidth] };
        });
        expect(surface.background).not.toBe("transparent");
        expect(surface.background).not.toMatch(/rgba\([^)]*,\s*0(?:\.\d+)?\)$/);
        expect(surface.borders).toEqual(["1px", "1px", "1px", "1px"]);
        await expect(message.locator(".feedback-message-content")).toHaveCSS("font-size", "14px");
        await expect(message.locator(".feedback-message-icon")).toHaveAttribute("aria-hidden", "true");
      }
      for (const width of [320, 390, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      }
      expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
      await page.screenshot({ path: test.info().outputPath(`messages-${theme}-${material}.png`), fullPage: true });
      await page.emulateMedia({ forcedColors: "active" });
      await expect(messages.first()).toHaveCSS("border-left-style", "solid");
      await expect(messages.first()).toHaveCSS("border-left-width", "1px");
    });
  }
