import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { expect, test, type Locator, type Page } from "@playwright/test";

// SCRUM-92: repairs, tyres and costs in the vehicle card, on the real API. Synthetic data only.

function fixture(command: string) {
  execFileSync(process.env.E2E_PYTHON || "python3", ["tests/e2e_server.py", command], {
    cwd: "../backend",
    env: { ...process.env, PYTHONPATH: ".", FLEET_FLOW_E2E: "true" },
    stdio: "pipe",
  });
}

/** Smallest valid one-page PDF (the server parses uploads strictly). */
function realPdf() {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << >> >>",
  ];
  let text = "%PDF-1.4\n";
  const offsets = objects.map((body, index) => {
    const offset = text.length;
    text += `${index + 1} 0 obj\n${body}\nendobj\n`;
    return offset;
  });
  const xref = text.length;
  text += `xref\n0 4\n0000000000 65535 f \n${offsets.map(value => `${String(value).padStart(10, "0")} 00000 n \n`).join("")}`;
  text += `trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(text, "latin1");
}

async function openService(page: Page, role = "editor") {
  await page.goto("/#vehicles");
  await page.getByLabel("Login", { exact: true }).fill(`e2e-${role}`);
  await page.getByLabel("Hasło", { exact: true }).fill("synthetic-e2e-password");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await page.getByRole("button", { name: "Szczegóły: Pojazd E2E", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Pojazd E2E" });
  await dialog.getByRole("tab", { name: "Przegląd" }).click();
  const history = dialog.getByRole("region", { name: "Naprawy, opony i koszty utrzymania" });
  await expect(history.getByRole("heading", { name: "Naprawy, opony i koszty" })).toBeVisible();
  return history;
}

async function addEntry(history: Locator, fields: {
  category: string; description: string; amount?: string; currency?: string; workshop?: string; odometer?: string;
}) {
  await history.getByRole("button", { name: "Dodaj wpis", exact: true }).click();
  const form = history.getByRole("form", { name: "Nowy wpis serwisowy" });
  await form.getByLabel("Kategoria").selectOption({ label: fields.category });
  if (fields.odometer) await form.getByLabel(/^Przebieg/).fill(fields.odometer);
  await form.getByLabel("Opis wykonanej pracy").fill(fields.description);
  if (fields.workshop) await form.getByLabel(/^Warsztat/).fill(fields.workshop);
  if (fields.amount) await form.getByLabel(/^Kwota/).fill(fields.amount);
  if (fields.currency) await form.getByLabel("Waluta").selectOption(fields.currency);
  await form.getByRole("button", { name: "Dodaj wpis", exact: true }).click();
  await expect(history.getByText("Dodano wpis serwisowy.")).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  fixture("reset-case");
  await page.route("**/*", route =>
    new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
});

test("SCRUM-92: entries with costs per currency, a document, correction and archive", async ({ page }) => {
  const history = await openService(page);
  await expect(history.getByText("Brak wpisów w tym okresie")).toBeVisible();

  // Validation names the problem before anything is sent.
  await history.getByRole("button", { name: "Dodaj wpis", exact: true }).click();
  const form = history.getByRole("form", { name: "Nowy wpis serwisowy" });
  await form.getByLabel("Opis wykonanej pracy").fill("Próba");
  await form.getByLabel(/^Kwota/).fill("12,345");
  await form.getByRole("button", { name: "Dodaj wpis", exact: true }).click();
  await expect(form.getByRole("alert")).toContainText("dwoma miejscami");
  page.once("dialog", dialog => void dialog.accept());
  await form.getByRole("button", { name: "Anuluj", exact: true }).click();

  await addEntry(history, {
    category: "Opony", description: "Wymiana opon zimowych", amount: "900", currency: "PLN", workshop: "Serwis testowy", odometer: "120 500",
  });
  await addEntry(history, { category: "Pozostałe", description: "Myjnia testowa", amount: "120", currency: "EUR" });
  const list = history.getByRole("list", { name: "Wpisy serwisowe" });
  const tyres = list.getByRole("listitem").filter({ hasText: "Wymiana opon zimowych" });
  await expect(tyres).toContainText("Opony");
  await expect(tyres).toContainText(/900,00\s?zł/);
  await expect(tyres).toContainText("120 500 km");
  // Two currencies, two separate sums.
  const summary = history.getByLabel(/^Koszty:/);
  await expect(summary).toContainText(/900,00\s?zł/);
  await expect(summary).toContainText(/120,00\s?€/);

  const monthly = summary.getByRole("table", { name: "Koszty według miesięcy" });
  await expect(monthly).toBeHidden();
  await summary.locator("summary").click();
  await expect(monthly).toBeVisible();
  await tyres.locator("summary").click();
  // An invoice from the shared private store.
  await tyres.getByLabel(/^Dodaj fakturę lub dokument do wpisu/).setInputFiles({
    name: "faktura-opony.pdf", mimeType: "application/pdf", buffer: realPdf(),
  });
  await expect(tyres.getByRole("list", { name: /^Dokumenty wpisu/ })).toContainText("faktura-opony.pdf");

  // Correction keeps the entry and updates the sum.
  await tyres.getByRole("button", { name: "Edytuj", exact: true }).click();
  const edit = history.getByRole("form", { name: "Edycja wpisu serwisowego" });
  await edit.getByLabel(/^Kwota/).fill("950,50");
  await edit.getByRole("button", { name: "Zapisz zmiany", exact: true }).click();
  await expect(history.getByText("Zapisano zmiany wpisu.")).toBeVisible();
  await expect(summary).toContainText(/950,50\s?zł/);

  // Archive needs a reason, leaves the sums and can be restored.
  const wash = list.getByRole("listitem").filter({ hasText: "Myjnia testowa" });
  await wash.locator("summary").click();
  await wash.getByRole("button", { name: "Archiwizuj", exact: true }).click();
  const archive = history.getByRole("form", { name: "Archiwizacja wpisu" });
  await archive.getByLabel("Powód archiwizacji").fill("Duplikat faktury");
  await archive.getByRole("button", { name: "Przenieś do archiwum", exact: true }).click();
  await expect(history.getByText(/Wpis przeniesiono do archiwum/)).toBeVisible();
  await expect(summary).not.toContainText("€");
  await history.getByLabel("Pokaż archiwum").check();
  const archived = list.getByRole("listitem").filter({ hasText: "Myjnia testowa" });
  await archived.locator("summary").click();
  await expect(archived).toContainText("W archiwum: Duplikat faktury");
  await archived.getByRole("button", { name: "Przywróć", exact: true }).click();
  await expect(history.getByText("Wpis przywrócono.")).toBeVisible();
  await history.getByLabel("Pokaż archiwum").uncheck();
  await expect(history.getByLabel(/^Koszty:/)).toContainText(/120,00\s?€/);

  // Category filter.
  await history.getByRole("combobox", { name: /^Kategoria/ }).selectOption({ label: "Opony" });
  await expect(list.locator(":scope > li")).toHaveCount(1);

  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))).toEqual([]);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("SCRUM-92: a viewer reads the history without edit actions", async ({ page }) => {
  const history = await openService(page, "viewer");
  await expect(history.getByRole("button", { name: "Dodaj wpis" })).toHaveCount(0);
  await expect(history.getByLabel(/^Koszty:/)).toContainText("Brak kosztów w tym okresie.");
});
