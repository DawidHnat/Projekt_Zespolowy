import { expect, test, type Page } from "@playwright/test";

// SCRUM-187: account screens explain failures. Synthetic API responses only.

const token = "A".repeat(43);
const connection = "Nie można połączyć się z serwerem Fleet-Flow. Sprawdź połączenie i spróbuj ponownie.";
const account = {
  id: "22222222-2222-4222-8222-222222222222", username: "adm", first_name: "Anna", last_name: "Próba", display_name: "Anna Próba",
  email: "a@example.com", role: "admin", status: "active", needs_activation: false, version: 3,
};
type Reply = "offline" | [number, unknown];
const failure = (status: number, code: string): Reply => [status, { error: { code } }];

async function mock(page: Page, signedIn: boolean) {
  const state = { signedIn, replies: {} as Record<string, Reply>, calls: [] as string[] };
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await page.route("**/api/v1/**", route => {
    const request = route.request();
    const key = `${request.method()} ${new URL(request.url()).pathname.replace("/api/v1", "")}`;
    state.calls.push(key);
    const reply = state.replies[key];
    if (reply === "offline") return route.abort("internetdisconnected");
    if (reply) return route.fulfill({ status: reply[0], json: reply[1] });
    if (key === "GET /auth/me")
      return state.signedIn
        ? route.fulfill({ json: { user: { id: account.id, username: "adm", display_name: "Anna Próba", role: "admin" } } })
        : route.fulfill({ status: 401, json: { error: { code: "UNAUTHENTICATED" } } });
    if (key === "GET /auth/profile")
      return route.fulfill({ json: { username: "adm", display_name: "Anna Próba", first_name: "Anna", last_name: "Próba", email: "a@example.com", role: "admin" } });
    if (key === "GET /admin/users") return route.fulfill({ json: { items: [account], page: 1, page_size: 25, total: 1 } });
    return route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE" } } });
  });
  return state;
}

async function setPassword(page: Page, value: string, button: string) {
  await page.getByLabel("Nowe hasło", { exact: true }).fill(value);
  await page.getByLabel("Powtórz hasło", { exact: true }).fill(value);
  await page.getByRole("button", { name: button, exact: true }).click();
}

test("SCRUM-187: login and profile explain a lost connection", async ({ page }) => {
  const state = await mock(page, false);
  await page.goto("/");
  state.replies["POST /auth/login"] = "offline";
  await page.getByLabel("Login", { exact: true }).fill("adm");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText(connection);
  state.replies["POST /auth/login"] = failure(401, "INVALID_CREDENTIALS");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Niepoprawny login lub hasło.");

  state.signedIn = true;
  await page.goto("/#profile");
  await page.reload();
  await page.getByRole("button", { name: "Zmień adres e-mail", exact: true }).click();
  const form = page.getByRole("form", { name: "Zmiana adresu e-mail", exact: true });
  await form.getByLabel("Nowy adres e-mail", { exact: true }).fill("n@example.com");
  await form.getByLabel("Aktualne hasło", { exact: true }).fill("synthetic-password");
  state.replies["POST /auth/email/change/request"] = "offline";
  await form.getByRole("button", { name: "Wyślij link potwierdzający", exact: true }).click();
  await expect(form.getByRole("alert")).toHaveText(connection);
  await expect(form.getByLabel("Nowy adres e-mail", { exact: true })).toHaveValue("n@example.com");

  await page.goto(`/#confirm-email?token=${token}`);
  state.replies["POST /auth/email/change/confirm"] = "offline";
  await page.getByRole("button", { name: "Potwierdź zmianę adresu", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText(connection);
});

test("SCRUM-187: account administration explains a lost connection and a missing account", async ({ page }) => {
  const state = await mock(page, true);
  state.replies["GET /admin/users"] = "offline";
  await page.goto("/#users");
  const list = page.locator(".accounts-error");
  await expect(list).toContainText(connection);
  delete state.replies["GET /admin/users"];
  await list.getByRole("button", { name: "Spróbuj ponownie", exact: true }).click();
  await page.getByRole("button", { name: "Edytuj konto adm", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Status konta").selectOption("blocked");
  const cases: [Reply, string][] = [
    ["offline", connection],
    [failure(404, "ACCOUNT_NOT_FOUND"), "Konto już nie istnieje. Zamknij formularz i odśwież listę."],
    [failure(409, "LAST_ADMIN"), "Zachowaj co najmniej jednego aktywnego administratora."],
  ];
  for (const [reply, text] of cases) {
    state.replies[`PATCH /admin/users/${account.id}`] = reply;
    await dialog.getByRole("button", { name: "Zapisz zmiany", exact: true }).click();
    await expect(dialog.getByRole("alert")).toHaveText(text);
    await expect(dialog.getByLabel("Status konta")).toHaveValue("blocked");
  }
});

test("SCRUM-187: activation counts characters like the server and explains a lost connection", async ({ page }) => {
  const state = await mock(page, false);
  await page.goto(`/#activate-account?token=${token}`);
  await setPassword(page, "😀".repeat(6), "Aktywuj konto");
  await expect(page.getByRole("alert")).toHaveText("Nowe hasło musi mieć co najmniej 12 znaków.");
  expect(state.calls).not.toContain("POST /auth/activation/confirm");
  state.replies["POST /auth/activation/confirm"] = "offline";
  await setPassword(page, "😀".repeat(12), "Aktywuj konto");
  await expect(page.getByRole("alert")).toHaveText(connection);
  state.replies["POST /auth/activation/confirm"] = failure(400, "INVALID_ACTIVATION");
  await setPassword(page, "synthetic-password", "Aktywuj konto");
  await expect(page.getByRole("alert")).toContainText("Link jest niepoprawny lub wygasł.");
});

test("SCRUM-187: a reset opened from the recovery form returns to signing in", async ({ page }) => {
  const state = await mock(page, false);
  await page.goto("/");
  await page.getByRole("button", { name: "Nie pamiętam hasła", exact: true }).click();
  await page.evaluate(value => { window.location.hash = `#reset-password?token=${value}`; }, token);
  state.replies["POST /auth/password/confirm"] = [200, { ok: true }];
  await setPassword(page, "synthetic-password", "Zapisz nowe hasło");
  await expect(page.getByRole("status")).toHaveText("Hasło zostało zmienione. Zaloguj się nowym hasłem.");
  await expect(page.getByLabel("Hasło", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Zaloguj się", exact: true })).toBeVisible();
});
