import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// SCRUM-115: copying the reference of a server failure. Synthetic API responses only.

const id = "0123456789abcdef0123456789abcdef";

async function mock(page: Page, reference: string | null = id) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.route("**/api/v1/**", route => {
    if (new URL(route.request().url()).pathname.endsWith("/auth/me"))
      return route.fulfill({ json: { user: { id: "11111111-1111-4111-8111-111111111111", username: "u", display_name: "Anna Próba", role: "editor" } } });
    return route.fulfill({
      status: 503, headers: reference ? { "X-Correlation-ID": reference } : {},
      json: { error: { code: "DATABASE_UNAVAILABLE", message: "SQL https://x.example a@b.pl" } },
    });
  });
}

async function profileAlert(page: Page) {
  await page.goto("/#profile");
  const alert = page.getByRole("alert").filter({ hasText: "Nie można pobrać profilu." });
  await expect(alert).toBeVisible();
  return alert;
}

test("SCRUM-115: the ID is copied with the keyboard and stays with the fixed screen text", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await mock(page);
  const alert = await profileAlert(page);
  await expect(alert).toContainText(`ID zgłoszenia: ${id}`);
  await expect(alert).not.toContainText(/SQL|example|@/);
  const button = alert.getByRole("button", { name: "Kopiuj ID", exact: true });
  await button.focus();
  await page.keyboard.press("Enter");
  const copied = alert.getByRole("button", { name: "Skopiowano ID", exact: true });
  await expect(copied).toBeFocused();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(id);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("SCRUM-115: the fleet notice offers the same action and keeps retry", async ({ page }) => {
  await mock(page);
  await page.goto("/#vehicles");
  const notice = page.locator(".fleet-notice[role=alert]").first();
  await expect(notice).toContainText(`ID zgłoszenia: ${id}`);
  await expect(notice.getByRole("button", { name: "Kopiuj ID", exact: true })).toBeVisible();
  await expect(notice.getByRole("button", { name: "Ponów", exact: true })).toBeVisible();
});

test("SCRUM-115: a failed copy selects the ID and says how to continue", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await mock(page);
  const alert = await profileAlert(page);
  await alert.getByRole("button", { name: "Kopiuj ID", exact: true }).click();
  await expect(alert).toContainText("Nie udało się skopiować. ID jest zaznaczone, skopiuj je ręcznie.");
  expect(await page.evaluate(() => getSelection()!.toString())).toBe(id);
});

for (const [name, reference] of [["missing", null], ["unsafe", "a@b.pl/secret"], ["short", "abc"]] as const)
test(`SCRUM-115: a ${name} ID leaves a plain message`, async ({ page }) => {
  await mock(page, reference);
  const alert = await profileAlert(page);
  await expect(alert).not.toContainText("ID zgłoszenia");
  await expect(alert.getByRole("button", { name: "Kopiuj ID" })).toHaveCount(0);
  await expect(alert.getByRole("button", { name: "Spróbuj ponownie" })).toBeVisible();
});

test("SCRUM-115: the reference is accessible in both themes and materials", async ({ page }) => {
  await mock(page);
  await profileAlert(page);
  for (const theme of ["light", "dark"]) for (const material of ["solid", "glass"]) {
    await page.evaluate(([value, style]) => {
      document.documentElement.dataset.theme = value;
      document.documentElement.dataset.material = style;
    }, [theme, material]);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    const result = await new AxeBuilder({ page }).include(".profile-card").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) })), `${theme} ${material}`).toEqual([]);
  }
  await page.screenshot({ path: test.info().outputPath("error-reference.png") });
});
