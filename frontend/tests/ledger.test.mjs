import { test } from "node:test";
import assert from "node:assert/strict";
import {
  directionsUrl, dropPlace, orderErrorMessage, reorderState, draftError, draftFromEntry, emptyDraft, ledgerErrorMessage, monthValue,
  parseDistance, yearOptions,
} from "../src/features/trips/model/ledger.ts";

test("months and years of the picker", () => {
  assert.equal(monthValue(2026, 3), "2026-03");
  assert.deepEqual(yearOptions(2026, 2), [2026, 2025, 2024]);
});

test("directions need both places and are never an invented route", () => {
  assert.equal(directionsUrl("Gdańsk", null), null);
  assert.equal(directionsUrl(" ", "Sopot"), null);
  const url = new URL(directionsUrl("Gdańsk, Długa 1", "Sopot"));
  assert.equal(url.hostname, "www.google.com");
  assert.equal(url.searchParams.get("origin"), "Gdańsk, Długa 1");
  assert.equal(url.searchParams.get("destination"), "Sopot");
});

test("distance accepts a Polish comma and refuses other text", () => {
  assert.equal(parseDistance("12,5"), "12.5");
  assert.equal(parseDistance(""), null);
  assert.equal(parseDistance("1.2345"), undefined);
  assert.equal(parseDistance("-3"), undefined);
});

test("the draft explains the first problem in form order", () => {
  const draft = emptyDraft("2026-11-14");
  assert.equal(draftError(draft, true), "Wybierz pojazd.");
  draft.vehicle = { id: "v", name: "Auto" };
  assert.equal(draftError(draft, true), "");
  draft.start_time = "9:00";
  assert.match(draftError(draft, true), /GG:MM/);
  draft.start_time = "10:00"; draft.end_time = "09:00";
  assert.match(draftError(draft, true), /przed początkiem/);
  draft.end_time = ""; draft.distance = "abc";
  assert.match(draftError(draft, true), /kilometrach/);
});

const webfleet = {
  id: "t", origin: "webfleet", day: "2026-11-02", start_at: "2026-11-02T07:00:00+00:00", end_at: null,
  start_label: "Sopot", end_label: "Gdynia Port", distance_km: 9.75,
  source: { start_address: "Sopot", end_address: "Gdynia", distance_km: null },
  corrected: true, driver: null, purpose: null, description: null, excluded: null,
  missing: ["driver", "purpose"], complete: false,
  vehicle: { id: "v", name: "Auto", license_plate: null, photo_version: 0, archived: false },
  version: 3, updated_at: null, updated_by: null,
};

test("a WEBFLEET draft edits only the corrections over the source", () => {
  const draft = draftFromEntry(webfleet);
  assert.equal(draft.start_label, "");
  assert.equal(draft.end_label, "Gdynia Port");
  assert.equal(draft.distance, "9.75");
  assert.equal(draft.start_time, "08:00");
});

test("an entry without its start time opens with an empty time, not 00:00", () => {
  const untimed = { ...webfleet, origin: "manual", source: null, start_time_known: false, start_at: "2026-11-01T23:00:00+00:00" };
  assert.equal(draftFromEntry(untimed).start_time, "");
  assert.equal(draftFromEntry({ ...untimed, start_time_known: true }).start_time, "00:00");
});

test("known refusals have readable messages", () => {
  assert.match(ledgerErrorMessage("LICENSE_INCOMPATIBLE", "x"), /kategorii/);
  assert.equal(ledgerErrorMessage("OTHER", "fallback"), "fallback");
});

test("reordering needs an editor, one vehicle, the order sort and active entries", () => {
  const base = { canEdit: true, vehicle: true, sort: "order", excludedView: false };
  assert.equal(reorderState(base).enabled, true);
  assert.deepEqual(reorderState({ ...base, canEdit: false }), { enabled: false, hint: "" });
  assert.match(reorderState({ ...base, vehicle: false }).hint, /Wybierz pojazd/);
  assert.match(reorderState({ ...base, sort: "newest" }).hint, /Kolejność/);
  assert.match(reorderState({ ...base, excludedView: true }).hint, /aktywnych/);
});

test("a drop lands before or after the row and conflicts are explained", () => {
  assert.equal(dropPlace(10, 0, 40), "before");
  assert.equal(dropPlace(30, 0, 40), "after");
  assert.match(orderErrorMessage("VERSION_CONFLICT", "x"), /ktoś inny/);
  assert.equal(orderErrorMessage("OTHER", "fallback"), "fallback");
});
