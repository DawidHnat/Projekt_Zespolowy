import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Page, type Route } from "@playwright/test";

// SCRUM-59: inspection/insurance terms and scans. Synthetic files only.

const vehicle = "11111111-1111-4111-8111-111111111111";
const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPQyVsBAAIMAUNPmq6sAAAAAElFTkSuQmCC", "base64");
const pdf = (name: string) => ({ name, mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 synthetic") });

/** Smallest valid one-page PDF: the server parses it strictly, so offsets must be exact.
 * A marker goes into the page content stream, where the server keeps it for the synthetic
 * scanner (the same place as the backend tests); it is never real malware. */
function realPdf(marker = "") {
  const content = marker ? `% ${marker}\n` : "";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << >>${marker ? " /Contents 4 0 R" : ""} >>`,
    ...(marker ? [`<< /Length ${content.length} >>\nstream\n${content}endstream`] : []),
  ];
  let text = "%PDF-1.4\n";
  const offsets = objects.map((body, index) => {
    const offset = text.length;
    text += `${index + 1} 0 obj\n${body}\nendobj\n`;
    return offset;
  });
  const xref = text.length;
  const size = objects.length + 1;
  text += `xref\n0 ${size}\n0000000000 65535 f \n${offsets.map(value => `${String(value).padStart(10, "0")} 00000 n \n`).join("")}`;
  text += `trailer\n<< /Size ${size} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(text, "latin1");
}
type Item = { id: string; kind: string; name: string; mime_type: string; status: string; available: boolean; [key: string]: unknown };

function item(id: string, kind: string, name: string, extra: Partial<Item> = {}): Item {
  return {
    id, vehicle_id: vehicle, kind, name, mime_type: "application/pdf", size_bytes: 1536, status: "clean", available: true,
    code: null, version: 1, created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T10:00:00Z", ...extra,
  };
}

async function open(page: Page, role = "editor") {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Pojazd E2E" });
  await dialog.getByRole("tab", { name: "Przegląd" }).click();
  await expect(dialog.getByRole("heading", { name: "Badanie techniczne i polisa" })).toBeVisible();
  return dialog;
}

async function mockDocuments(page: Page, items: Item[] = []) {
  const state = {
    vehicle_id: vehicle, card_version: 4, inspection_due_on: "2020-01-31" as string | null, insurance_due_on: null as string | null,
    limits: { max_file_bytes: 10485760, max_files_per_kind: 3, photo_max_edge_px: 1024 },
    photo: { available: false, version: 0, status: "none", code: null, mime_type: null, size_bytes: null, width_px: null, height_px: null, updated_at: null },
    items,
  };
  const calls: string[] = [];
  const hooks: { next?: (route: Route) => Promise<void> } = {};
  await page.route(`**/api/v1/fleet/vehicles/${vehicle}/documents**`, async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname.split("/documents")[1];
    calls.push(`${request.method()} ${path}`);
    if (request.method() !== "GET" && hooks.next) {
      const next = hooks.next;
      hooks.next = undefined;
      return next(route);
    }
    if (path.endsWith("/content")) return route.fulfill({ contentType: "application/pdf", body: "%PDF-1.4 synthetic" });
    if (request.method() === "PATCH") {
      const { card_version, ...dates } = request.postDataJSON();
      expect(card_version).toBe(state.card_version);
      Object.assign(state, dates, { card_version: card_version + 1 });
    } else if (request.method() === "POST" || request.method() === "PUT") {
      const body = request.postDataBuffer()!.toString("utf8");
      const name = /filename="([^"]+)"/.exec(body)![1];
      const id = path.slice(1) || `new-${state.items.length}`;
      const kind = /name="kind"\r\n\r\n(\w+)/.exec(body)?.[1] ?? state.items.find(value => value.id === id)!.kind;
      const saved = item(id, kind, name);
      state.items = [...state.items.filter(value => value.id !== id), saved];
      return route.fulfill({ status: request.method() === "POST" ? 201 : 200, json: saved });
    } else if (request.method() === "DELETE") {
      state.items = state.items.filter(value => `/${value.id}` !== path);
      return route.fulfill({ json: { ok: true } });
    }
    return route.fulfill({ json: state });
  });
  return { state, calls, hooks };
}

async function accessible(page: Page, state: string) {
  const result = await new AxeBuilder({ page }).include("dialog[open]").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) })), state).toEqual([]);
}

const fail = (status: number, code: string) => (route: Route) =>
  route.fulfill({ status, json: { error: { code, message: "synthetic" } } });

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", "reset-case"], {
    cwd: "../backend", env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" }, stdio: "pipe",
  });
  await page.route("**/*", route => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-59: terms are edited, a version conflict keeps the draft and empty values stay empty", async ({ page }) => {
  const { state, hooks } = await mockDocuments(page);
  const dialog = await open(page);
  await expect(dialog.getByText("31.01.2020")).toBeVisible();
  await expect(dialog.getByText(/termin minął/)).toBeVisible();
  await expect(dialog.getByText("OC ważne do: Brak danych")).toBeVisible();

  await dialog.getByRole("button", { name: "Edytuj terminy" }).click();
  await expect(dialog.getByRole("button", { name: "Zapisz terminy" })).toBeDisabled();
  await dialog.getByRole("button", { name: /^OC ważne do:/ }).click();
  await page.locator(".flatpickr-calendar.open .flatpickr-day.today").click();
  const chosen = await dialog.getByRole("button", { name: /^OC ważne do:/ }).textContent();
  hooks.next = fail(409, "VERSION_CONFLICT");
  state.card_version = 7;
  await dialog.getByRole("button", { name: "Zapisz terminy" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Kartoteka zmieniła się");
  await dialog.getByRole("button", { name: "Wczytaj aktualne dane" }).click();
  await expect(dialog.getByRole("button", { name: /^OC ważne do:/ })).toHaveText(chosen!);
  await dialog.getByRole("button", { name: "Zapisz terminy" }).click();
  await expect(dialog.getByRole("status").filter({ hasText: "Zapisano terminy" })).toBeVisible();
  expect(state.insurance_due_on).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  expect(state.inspection_due_on).toBe("2020-01-31");

  await dialog.getByRole("button", { name: "Edytuj terminy" }).click();
  await dialog.getByRole("button", { name: /^Wyczyść datę: Następne badanie/ }).click();
  let warning = "";
  page.once("dialog", prompt => {
    warning = prompt.message();
    void prompt.dismiss();
  });
  await page.mouse.click(3, 80);
  expect(warning).toContain("niezapisane zmiany");
  await expect(dialog.getByRole("button", { name: "Zapisz terminy" })).toBeEnabled();
  page.once("dialog", prompt => prompt.dismiss());
  await dialog.getByRole("tab", { name: "Pojazd" }).click();
  await expect(dialog.getByRole("button", { name: "Zapisz terminy" })).toBeVisible();
  await dialog.getByRole("button", { name: "Anuluj" }).click();
  await expect(dialog.getByText("31.01.2020")).toBeVisible();
});

test("SCRUM-59: scans are added, downloaded, replaced and removed only after confirmation", async ({ page }) => {
  const long = `${"bardzo-dluga-nazwa-".repeat(5)}.pdf`;
  const { state, calls, hooks } = await mockDocuments(page, [item("a", "inspection", long)]);
  const dialog = await open(page);
  await dialog.locator("summary").filter({ hasText: "Następne badanie" }).click();
  await dialog.locator("summary").filter({ hasText: "OC ważne do" }).click();
  const list = dialog.getByRole("list", { name: "Skany: Badanie techniczne" });
  await expect(list).toContainText("PDF · 1,5 KB · Sprawdzony");
  await expect(dialog.getByText("Brak skanów.")).toBeVisible();
  expect(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true);

  await dialog.getByLabel("Dodaj skan: Polisa").setInputFiles({ ...pdf("zly.svg"), mimeType: "image/svg+xml" });
  await expect(dialog.getByRole("alert")).toContainText("PDF, JPG lub PNG");
  expect(calls.some(call => call.startsWith("POST"))).toBe(false);

  let release = () => {};
  const gate = new Promise<void>(resolve => { release = resolve; });
  hooks.next = async route => { await gate; await route.fulfill({ status: 503, json: { error: { code: "DATABASE_UNAVAILABLE" } } }); };
  await dialog.getByLabel("Dodaj skan: Polisa").setInputFiles(pdf("polisa.pdf"));
  await expect(dialog.getByText("Wysyłanie pliku…")).toBeVisible();
  release();
  await expect(dialog.getByRole("alert")).toContainText("Nie udało się wysłać pliku");
  await expect(list).toContainText(long);
  await dialog.getByLabel("Dodaj skan: Polisa").setInputFiles(pdf("zażółć polisa.pdf"));
  await expect(dialog.getByRole("list", { name: "Skany: Polisa" })).toContainText("zażółć polisa.pdf");

  const downloading = page.waitForEvent("download");
  await dialog.getByRole("button", { name: `Pobierz: ${long}` }).click();
  expect((await downloading).suggestedFilename()).toBe(long);

  // A failed replacement keeps the previous document.
  hooks.next = fail(503, "STORAGE_WRITE_FAILED");
  await dialog.getByLabel("Dodaj skan: Polisa").setInputFiles(pdf("druga.pdf"));
  await expect(dialog.getByRole("alert")).toContainText("Nie udało się zapisać pliku w magazynie");
  await expect(dialog.getByRole("alert")).not.toContainText("Poprzedni dokument");
  hooks.next = fail(503, "SCANNER_UNAVAILABLE");
  await dialog.getByLabel(`Zastąp: ${long}`).setInputFiles(pdf("nowe.pdf"));
  await expect(dialog.getByText(/Zastąpić/)).toBeVisible();
  await dialog.getByRole("button", { name: "Zastąp plik" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Poprzedni dokument został zachowany");
  await expect(list).toContainText(long);
  await dialog.getByLabel(`Zastąp: ${long}`).setInputFiles(pdf("nowe.pdf"));
  await dialog.getByRole("button", { name: "Zastąp plik" }).click();
  await expect(list).toContainText("nowe.pdf");

  await dialog.getByRole("button", { name: "Usuń: nowe.pdf" }).click();
  await expect(dialog.getByRole("button", { name: "Usuń plik" })).toBeFocused();
  await dialog.getByRole("button", { name: "Anuluj" }).click();
  expect(state.items).toHaveLength(2);
  await dialog.getByRole("button", { name: "Usuń: nowe.pdf" }).click();
  await page.keyboard.press("Enter");
  await expect(list).toHaveCount(0);
  expect(state.items).toHaveLength(1);
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain("polisa.pdf");
});

for (const theme of ["light", "dark"])
test(`SCRUM-59: unchecked files, full section, viewer and accessibility ${theme}`, async ({ page }) => {
  await mockDocuments(page, [
    item("a", "inspection", "a.pdf", { status: "scanner_unavailable", available: false }),
    item("b", "inspection", "b.pdf", { status: "quarantined", available: false }), item("c", "inspection", "c.pdf"),
  ]);
  const dialog = await open(page);
  await dialog.locator("summary").filter({ hasText: "Następne badanie" }).click();
  for (const material of ["solid", "glass"]) {
    await page.evaluate(([value, style]) => {
      document.documentElement.dataset.theme = value;
      document.documentElement.dataset.material = style;
    }, [theme, material]);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await accessible(page, `${theme} ${material}`);
  }
  await expect(dialog.getByText(/pobieranie zablokowane/)).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Pobierz: a.pdf" })).toHaveCount(0);
  await expect(dialog.getByLabel("Dodaj skan: Badanie techniczne")).toBeDisabled();
  await expect(dialog.getByText("Pliki: 3 z 3.", { exact: false })).toBeVisible();
  await page.screenshot({ path: test.info().outputPath(`documents-${theme}.png`) });
});

test("SCRUM-59: viewer reads without edit controls and a failed read can be retried", async ({ page }) => {
  let broken = true;
  await mockDocuments(page, [item("c", "insurance", "c.pdf")]);
  await page.route(`**/api/v1/fleet/vehicles/${vehicle}/documents`, route => broken ? fail(503, "DATABASE_UNAVAILABLE")(route) : route.fallback());
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill("e2e-viewer");
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Pojazd E2E" });
  await dialog.getByRole("tab", { name: "Przegląd" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Nie można pobrać dokumentów");
  broken = false;
  await dialog.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await dialog.locator("summary").filter({ hasText: "OC ważne do" }).click();
  await expect(dialog.getByRole("button", { name: "Pobierz: c.pdf" })).toBeVisible();
  for (const name of ["Edytuj terminy", "Usuń: c.pdf"]) await expect(dialog.getByRole("button", { name })).toHaveCount(0);
  await expect(dialog.locator("input[type=file]")).toHaveCount(0);
});

test("SCRUM-59 integration: the real API stores scans, holds unchecked files and keeps the previous scan", async ({ page }) => {
  // The E2E server uses the deterministic synthetic scanner: plain files are clean,
  // the quarantine marker keeps a file pending. Production keeps the fail-closed scanner.
  const dialog = await open(page);
  await dialog.locator("summary").filter({ hasText: "OC ważne do" }).click();
  const add = dialog.getByLabel("Dodaj skan: Polisa");
  const list = dialog.getByRole("list", { name: "Skany: Polisa" });
  await add.setInputFiles({ name: "skan ąę.png", mimeType: "image/png", buffer: png });
  await expect(list).toContainText("skan ąę.png");
  await expect(list).toContainText("Sprawdzony");
  await expect(dialog.getByRole("button", { name: "Pobierz: skan ąę.png" })).toBeVisible();
  await add.setInputFiles(pdf("uszkodzony.pdf"));
  await expect(dialog.getByRole("alert")).toContainText("Plik jest uszkodzony");
  await add.setInputFiles({ name: "polisa.pdf", mimeType: "application/pdf", buffer: realPdf("FLEET-FLOW-SYNTHETIC-QUARANTINE-PENDING") });
  await expect(list).toContainText("polisa.pdf");
  await expect(list).toContainText("Oczekuje na kontrolę bezpieczeństwa");
  await expect(dialog.getByRole("button", { name: "Pobierz: polisa.pdf" })).toHaveCount(0);
  await expect(list.getByRole("listitem")).toHaveCount(2);

  // An unchecked replacement is refused and the stored, checked scan stays.
  await dialog.getByLabel("Zastąp: skan ąę.png").setInputFiles({ name: "nowa.pdf", mimeType: "application/pdf", buffer: realPdf("FLEET-FLOW-SYNTHETIC-QUARANTINE-PENDING") });
  await dialog.getByRole("button", { name: "Zastąp plik" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Poprzedni dokument został zachowany");

  await page.reload();
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  await dialog.getByRole("tab", { name: "Przegląd" }).click();
  await dialog.locator("summary").filter({ hasText: "OC ważne do" }).click();
  await expect(list.getByRole("listitem")).toHaveCount(2);
  await expect(dialog.getByRole("button", { name: "Pobierz: skan ąę.png" })).toBeVisible();
  for (const name of ["skan ąę.png", "polisa.pdf"]) {
    await dialog.getByRole("button", { name: `Usuń: ${name}` }).click();
    await dialog.getByRole("button", { name: "Usuń plik" }).click();
    await expect(list.getByText(name)).toHaveCount(0);
  }
  await expect(list).toHaveCount(0);
});

test("SCRUM-222: keep close and tabs visible, dismiss only on a backdrop click", async ({ page, isMobile }) => {
  await mockDocuments(page);
  const dialog = await open(page);
  await expect(dialog.getByText("Brak kosztów w tym okresie.")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("compact-service.png") });
  await page.setViewportSize({ width: isMobile ? 360 : 1160, height: 560 });
  const scans = dialog.locator("summary").filter({ hasText: "OC ważne do" });
  await expect(dialog.getByText("Brak skanów.").first()).toBeHidden();
  await scans.press("Enter");
  await expect(dialog.getByText("Brak skanów.").last()).toBeVisible();
  const close = dialog.getByRole("button", { name: "Zamknij szczegóły pojazdu" });
  const panel = dialog.getByRole("tabpanel");
  const before = await close.boundingBox();
  await panel.evaluate(node => { node.scrollTop = node.scrollHeight; });
  expect(await panel.evaluate(node => node.scrollTop)).toBeGreaterThan(0);
  expect(await close.boundingBox()).toEqual(before);
  await expect(dialog.getByRole("tab", { name: "Przegląd" })).toBeInViewport();
  expect(await panel.evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(1);
  const box = (await dialog.boundingBox())!;
  await page.mouse.move(box.x + 5, box.y + 80);
  await page.mouse.down();
  await page.mouse.move(3, 80);
  await page.mouse.up();
  await expect(dialog).toBeVisible();
  if (isMobile) await page.touchscreen.tap(3, 80);
  else await page.mouse.click(3, 80);
  await expect(dialog).toBeHidden();
  const opener = page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true });
  await expect(opener).toBeFocused();
  await opener.click();
  await close.click();
  await expect(dialog).toBeHidden();
});
