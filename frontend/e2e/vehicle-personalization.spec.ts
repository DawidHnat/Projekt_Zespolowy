import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";

async function login(page: Page, role = "editor") {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.getByRole("article", { name: "Kafelek Pojazd E2E", exact: true })).toBeVisible();
}

async function image(page: Page, color = "#1479e8", mimeType = "image/png") {
  const encoded = await page.evaluate(({ color, mimeType }) => {
    const canvas = document.createElement("canvas");
    canvas.width = 1200;
    canvas.height = 600;
    const context = canvas.getContext("2d")!;
    context.fillStyle = color;
    context.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL(mimeType).split(",")[1];
  }, { color, mimeType });
  const extension = mimeType.split("/")[1];
  return { name: `synthetic-photo.${extension}`, mimeType, buffer: Buffer.concat([Buffer.from(encoded, "base64"), Buffer.from("synthetic-private-metadata")]) };
}

const tile = (page: Page) => page.getByRole("article", { name: "Kafelek Pojazd E2E", exact: true });
const photo = (page: Page) => tile(page).getByRole("img", { name: "Zdjęcie: Pojazd E2E", exact: true });

test.beforeEach(async ({ page }) => {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-57/59: shared photo is re-encoded, stored by the API, seen by another account and replaced/deleted", async ({ page, browser }) => {
  const writes: string[] = [];
  const uploads: Buffer[] = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (["POST", "PUT", "PATCH", "DELETE"].includes(request.method()) && !path.includes("/auth/")) {
      writes.push(`${request.method()} ${path.replace(/[0-9a-f-]{36}/, "{id}")}`);
      if (request.method() === "PUT") uploads.push(request.postDataBuffer() ?? Buffer.alloc(0));
    }
  });
  await login(page);
  await page.getByRole("button", { name: "Zdjęcie: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/widzą je wszyscy użytkownicy z dostępem do floty/)).toBeVisible();
  await dialog.getByLabel("Zdjęcie pojazdu", { exact: true }).setInputFiles(await image(page));
  await expect(dialog.getByRole("button", { name: "Usuń zdjęcie", exact: true })).toBeEnabled();
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  await expect(photo(page)).toBeVisible();
  await expect(photo(page)).toHaveAttribute("src", /\/api\/v1\/fleet\/vehicles\/[0-9a-f-]{36}\/photo\/content\?v=1$/);
  expect(await photo(page).evaluate((img: HTMLImageElement) => [img.naturalWidth, img.naturalHeight])).toEqual([1024, 512]);
  // The browser re-encodes the image: the request is WebP without the original metadata.
  expect(uploads).toHaveLength(1);
  expect(uploads[0].includes(Buffer.from("image/webp"))).toBe(true);
  expect(uploads[0].includes(Buffer.from("synthetic-private-metadata"))).toBe(false);
  const uploaded = await photo(page).getAttribute("src");
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  await expect(dialog.getByRole("img", { name: "Zdjęcie: Pojazd E2E", exact: true })).toHaveAttribute("src", uploaded!);
  await page.getByRole("button", { name: "Zamknij szczegóły pojazdu", exact: true }).click();
  expect(await page.evaluate(() => indexedDB.databases().then(list => list.map(item => item.name)))).not.toContain("fleet-flow.vehicle-photos.v1");

  // Second account on another device (separate browser context) reads the same photo.
  const other = await browser.newContext();
  const viewer = await other.newPage();
  await viewer.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await login(viewer, "viewer");
  await expect(photo(viewer)).toHaveAttribute("src", uploaded!);
  expect(await photo(viewer).evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1024);
  await viewer.getByRole("button", { name: "Zdjęcie: Pojazd E2E", exact: true }).click();
  const viewerDialog = viewer.getByRole("dialog");
  await expect(viewerDialog.getByText(/Masz dostęp tylko do odczytu/)).toBeVisible();
  await expect(viewerDialog.getByLabel("Zdjęcie pojazdu", { exact: true })).toHaveCount(0);
  await expect(viewerDialog.getByRole("button", { name: "Usuń zdjęcie", exact: true })).toHaveCount(0);
  await viewerDialog.getByRole("button", { name: "Gotowe", exact: true }).click();

  await page.getByRole("button", { name: "Zdjęcie: Pojazd E2E", exact: true }).click();
  await dialog.getByLabel("Zdjęcie pojazdu", { exact: true }).setInputFiles(await image(page, "#138c76", "image/jpeg"));
  await expect(dialog.getByRole("img", { name: "Zdjęcie: Pojazd E2E", exact: true })).toHaveAttribute("src", /\?v=2$/);
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  await viewer.reload();
  await expect(photo(viewer)).toHaveAttribute("src", /\?v=2$/);

  await page.getByRole("button", { name: "Zdjęcie: Pojazd E2E", exact: true }).click();
  await dialog.getByRole("button", { name: "Usuń zdjęcie", exact: true }).click();
  await expect(dialog.getByRole("button", { name: "Usuń zdjęcie", exact: true })).toHaveCount(0);
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  await expect(photo(page)).toHaveCount(0);
  await viewer.reload();
  await expect(tile(viewer)).toBeVisible();
  await expect(photo(viewer)).toHaveCount(0);
  await other.close();
  expect(writes).toEqual(["PUT /api/v1/fleet/vehicles/{id}/photo", "PUT /api/v1/fleet/vehicles/{id}/photo", "DELETE /api/v1/fleet/vehicles/{id}/photo"]);
});

test("SCRUM-57/59: invalid images and refused server changes keep the previous photo with readable errors", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Zdjęcie: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const input = dialog.getByLabel("Zdjęcie pojazdu", { exact: true });
  await input.setInputFiles(await image(page, "#1479e8", "image/webp"));
  await expect(dialog.getByRole("button", { name: "Usuń zdjęcie", exact: true })).toBeEnabled();
  const existing = await dialog.getByRole("img", { name: "Zdjęcie: Pojazd E2E", exact: true }).getAttribute("src");
  await input.setInputFiles({ name: "not-a-photo.svg", mimeType: "image/svg+xml", buffer: Buffer.from("<svg/>") });
  await expect(dialog.getByRole("alert")).toContainText("JPG, PNG lub WebP");
  await input.setInputFiles({ name: "corrupt.png", mimeType: "image/png", buffer: Buffer.from("not a valid PNG") });
  await expect(dialog.getByRole("alert")).toContainText("Nie udało się odczytać obrazu");
  await input.setInputFiles({ name: "large.png", mimeType: "image/png", buffer: Buffer.alloc(10 * 1024 * 1024 + 1) });
  await expect(dialog.getByRole("alert")).toContainText("do 10 MB");
  // Server refusals (scanner down, pending check, archived card) never drop the stored photo.
  for (const [status, code, text] of [
    [503, "SCANNER_UNAVAILABLE", "Kontrola bezpieczeństwa jest niedostępna. Poprzednie zdjęcie zostało zachowane."],
    [409, "FILE_QUARANTINED", "Nowe zdjęcie czeka na kontrolę bezpieczeństwa. Poprzednie zdjęcie zostało zachowane."],
    [409, "VEHICLE_ARCHIVED", "Pojazd jest w archiwum. Przywróć go przed zmianą zdjęcia."],
  ] as const) {
    await page.route("**/api/v1/fleet/vehicles/*/photo", route => route.request().method() === "PUT"
      ? route.fulfill({ status, json: { error: { code, message: "synthetic" } }, headers: { "X-Correlation-ID": "synthetic-photo-ref" } })
      : route.fallback());
    await input.setInputFiles(await image(page, "#c2410c", "image/png"));
    await expect(dialog.getByRole("alert")).toContainText(text);
    await page.unroute("**/api/v1/fleet/vehicles/*/photo");
  }
  await expect(dialog.getByRole("img", { name: "Zdjęcie: Pojazd E2E", exact: true })).toHaveAttribute("src", existing!);
  await page.screenshot({ path: test.info().outputPath("photo-error.png"), fullPage: true });
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(photo(page)).toHaveAttribute("src", existing!);
});

test("SCRUM-57/59: a photo waiting for the security check is explained and its state read can be retried", async ({ page }) => {
  let broken = true;
  await page.route("**/api/v1/fleet/vehicles/*/documents", async route => {
    if (broken) return route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE", message: "synthetic" } } });
    const response = await route.fetch();
    const state = await response.json();
    return route.fulfill({ response, json: { ...state, photo: { ...state.photo, available: false, status: "quarantined", code: "SCAN_PENDING" } } });
  });
  await login(page);
  const opener = page.getByRole("button", { name: "Zdjęcie: Pojazd E2E", exact: true });
  await opener.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("alert")).toContainText("Nie można sprawdzić stanu zdjęcia");
  await dialog.getByRole("button", { name: "Gotowe", exact: true }).click();
  broken = false;
  await opener.click();
  await expect(dialog.getByRole("alert")).toHaveCount(0);
  await expect(dialog.getByRole("status")).toContainText("Zdjęcie oczekuje na kontrolę bezpieczeństwa");
  await expect(photo(page)).toHaveCount(0);
});

test("SCRUM-45: minimum card, cancel and settings preserve the layout draft", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await login(page);
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  await page.getByRole("button", { name: "Rozmiar: Pojazd E2E", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Małe", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Gotowe", exact: true }).click();
  await expect(tile(page)).toHaveCSS("width", "280px");
  await expect(tile(page)).toHaveCSS("height", "420px");
  await page.goto("/#settings");
  await page.getByRole("button", { name: "Ciemny", exact: true }).click();
  await page.getByRole("button", { name: "Klasyczny", exact: true }).click();
  await page.goto("/#vehicles");
  await expect(page.getByRole("button", { name: "Zapisz układ", exact: true })).toBeVisible();
  await expect(tile(page)).toHaveCSS("width", "280px");
  await page.setViewportSize({ width: 320, height: 568 });
  await expect(page.locator(".sidebar")).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  const card = (await tile(page).boundingBox())!;
  const footer = (await tile(page).locator("footer").boundingBox())!;
  expect(footer.y + footer.height).toBeLessThanOrEqual(card.y + card.height);
  await page.screenshot({ path: test.info().outputPath("minimum-card-dark.png"), fullPage: true });
  await page.getByRole("button", { name: "Anuluj", exact: true }).click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(tile(page)).toHaveCSS("width", "320px");
  await expect(tile(page)).toHaveCSS("height", "440px");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-material", "solid");
});

test("SCRUM-45: a vertical mobile resize preserves the saved desktop width", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await login(page);
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  await page.getByRole("button", { name: "Rozmiar: Pojazd E2E", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Duże", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Gotowe", exact: true }).click();
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await expect(tile(page)).toHaveCSS("width", "480px");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  const handle = page.getByRole("button", { name: "Zmień rozmiar: Pojazd E2E", exact: true });
  await handle.scrollIntoViewIfNeeded();
  const box = (await handle.boundingBox())!;
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 2, y + 50, { steps: 5 });
  await page.mouse.up();
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(tile(page)).toHaveCSS("width", "480px");
  await expect(tile(page)).toHaveCSS("height", "550px");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Edytuj układ", exact: true }).click();
  const visibleWidth = (await tile(page).boundingBox())!.width;
  await handle.scrollIntoViewIfNeeded();
  const nextBox = (await handle.boundingBox())!;
  const nextX = nextBox.x + nextBox.width / 2;
  const nextY = nextBox.y + nextBox.height / 2;
  await page.mouse.move(nextX, nextY);
  await page.mouse.down();
  await page.mouse.move(nextX - 50, nextY, { steps: 5 });
  await page.mouse.up();
  await page.getByRole("button", { name: "Zapisz układ", exact: true }).click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(tile(page)).toHaveCSS("width", `${Math.max(280, visibleWidth - 50)}px`);
  await expect(tile(page)).toHaveCSS("height", "550px");
});
