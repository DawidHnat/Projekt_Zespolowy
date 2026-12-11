import { test } from "node:test";
import assert from "node:assert/strict";
import {
  draftError, draftFromEntry, emptyDraft, entryBody, formatMoney, historyErrorMessage, parseAmount, parseOdometer, periodRange,
} from "../src/features/maintenance/model/history.ts";

test("periods cover a whole year or one calendar month, leap years included", () => {
  assert.deepEqual(periodRange(2026, null), { from: "2026-01-01", through: "2026-12-31" });
  assert.deepEqual(periodRange(2028, 2), { from: "2028-02-01", through: "2028-02-29" });
  assert.deepEqual(periodRange(2026, 11), { from: "2026-11-01", through: "2026-11-30" });
});

test("amounts and odometer accept Polish input and refuse anything else", () => {
  assert.equal(parseAmount("1 234,5"), "1234.50");
  assert.equal(parseAmount("450"), "450.00");
  assert.equal(parseAmount(""), null);
  assert.equal(parseAmount("1,234"), undefined);
  assert.equal(parseAmount("-3"), undefined);
  assert.equal(parseOdometer("120 500,5"), "120500.5");
  assert.equal(parseOdometer("abc"), undefined);
});

test("money stays in its own currency", () => {
  assert.match(formatMoney("1350.50", "PLN"), /1\s?350,50\s?zł/);
  assert.match(formatMoney("120.00", "EUR"), /120,00\s?€/);
});

test("the draft names the first problem and a cost needs a currency", () => {
  const draft = emptyDraft("2026-12-11");
  assert.match(draftError(draft, "2026-12-11"), /Opisz/);
  draft.description = "Wymiana opon";
  assert.equal(draftError(draft, "2026-12-11"), "");
  draft.performed_day = "2026-12-12";
  assert.match(draftError(draft, "2026-12-11"), /przyszłości/);
  draft.performed_day = "2026-12-01"; draft.amount = "12,345";
  assert.match(draftError(draft, "2026-12-11"), /dwoma miejscami/);
  draft.amount = "100"; draft.currency = "zł";
  assert.match(draftError(draft, "2026-12-11"), /trzy litery/);
});

const oil = {
  id: "e", vehicle_id: "v", category: "oil", performed_day: "2026-11-02", odometer_km: 111000, description: "Wymiana oleju",
  workshop: null, amount: null, currency: null, oil_change_id: "o", archived: null, attachments: [], version: 1,
  created_at: null, created_by: null, updated_at: null, updated_by: null,
};

test("a correction sends only changed fields, never the oil day or odometer", () => {
  const base = draftFromEntry(oil);
  const draft = { ...base, amount: "350", currency: "pln", odometer: "1" };
  assert.deepEqual(entryBody(draft, base, true), { amount: "350.00", currency: "PLN" });
  const created = entryBody({ ...emptyDraft("2026-12-01"), description: " Klocki " }, null, false);
  assert.equal(created.description, "Klocki");
  assert.equal(created.amount, null);
  assert.equal(created.currency, null);
});

test("refusals are explained", () => {
  assert.match(historyErrorMessage("OIL_ENTRY_LINKED", "x"), /archiwum/);
  assert.equal(historyErrorMessage("OTHER", "fallback"), "fallback");
});
