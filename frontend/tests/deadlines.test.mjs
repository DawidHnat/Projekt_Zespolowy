import { test } from "node:test";
import assert from "node:assert/strict";
import {
  deadlineErrorMessage,
  displayDay,
  dueText,
  normalizeAlertPreferences,
  resolutionText,
  ringGradient,
  ringSegments,
} from "../src/features/analytics/model/deadlines.ts";

test("due text separates today, future and overdue days", () => {
  assert.equal(dueText(0), "termin dzisiaj");
  assert.equal(dueText(1), "za 1 dzień");
  assert.equal(dueText(5), "za 5 dni");
  assert.equal(dueText(-1), "1 dzień po terminie");
  assert.equal(dueText(-22), "22 dni po terminie");
  assert.equal(displayDay("2026-12-31"), "31.12.2026");
});

test("finished cases keep what happened, including handled overdue deadlines", () => {
  assert.equal(resolutionText({ state: "done", resolution: "date_changed", new_due_on: "2027-01-10", reason: null }),
    "Rozwiązany zmianą terminu na 10.01.2027");
  assert.equal(resolutionText({ state: "done", resolution: "handled", new_due_on: null, reason: "Umówione" }),
    "Obsłużony bez zmiany terminu: Umówione");
  assert.equal(resolutionText({ state: "closed", resolution: null, new_due_on: null, reason: "Sprzedany" }), "Zamknięty: Sprzedany");
  assert.equal(resolutionText({ state: "open", resolution: null, new_due_on: null, reason: null }), "");
});

test("stored tile preferences are normalized", () => {
  assert.deepEqual(normalizeAlertPreferences(null), { hiddenTiles: [], ring: "urgency" });
  assert.deepEqual(normalizeAlertPreferences({ hiddenTiles: ["todo", "todo", "x"], ring: "kind" }),
    { hiddenTiles: ["todo"], ring: "kind" });
  assert.deepEqual(normalizeAlertPreferences({ hiddenTiles: "todo", ring: "pie" }), { hiddenTiles: [], ring: "urgency" });
});

const summary = {
  open: 4, todo: 1, overdue: 1, urgent: 2, most_urgent: null,
  by_kind: { inspection: 3, insurance: 1 },
  by_urgency: { overdue: 1, today: 1, urgent: 1, soon: 1 },
};

test("the ring switches between kind and urgency and covers the whole range", () => {
  assert.deepEqual(ringSegments(summary, "kind").map(part => [part.key, part.count]), [["inspection", 3], ["insurance", 1]]);
  assert.deepEqual(ringSegments(summary, "urgency").map(part => part.count), [1, 1, 1, 1]);
  assert.equal(ringGradient(ringSegments(summary, "kind")),
    "conic-gradient(var(--ring-accent) 0.00% 75.00%, var(--ring-success) 75.00% 100.00%)");
  assert.equal(ringGradient([]), "conic-gradient(var(--border) 0 100%)");
});

test("known refusals have readable messages", () => {
  assert.match(deadlineErrorMessage("REASON_REQUIRED", "x"), /Podaj powód/);
  assert.match(deadlineErrorMessage("CASE_OUTDATED", "x"), /poprzedniej daty/);
  assert.equal(deadlineErrorMessage("OTHER", "fallback"), "fallback");
});
