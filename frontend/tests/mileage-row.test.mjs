import { test } from "node:test";
import assert from "node:assert/strict";
import { formatDistance, missingDetails, rowDay } from "../src/features/trips/model/mileage-row.ts";

test("calendar dates keep their civil day and name the weekday (Friday, Saturday, Sunday)", () => {
  assert.deepEqual(rowDay("2026-12-11"), {
    day: "2026-12-11", date: "11.12.2026", weekday: "pt.", weekdayName: "piątek", weekend: false,
  });
  assert.deepEqual(rowDay("2026-12-12"), {
    day: "2026-12-12", date: "12.12.2026", weekday: "sob.", weekdayName: "sobota", weekend: true,
  });
  assert.equal(rowDay("2026-12-13").weekend, true);
  assert.equal(rowDay("2026-12-13").weekdayName, "niedziela");
  assert.equal(rowDay("2026-12-14").weekday, "pon.");
});

test("timestamps use the Europe/Warsaw day around midnight, also across DST", () => {
  // 23:30 UTC on Friday is already Saturday 00:30 in Warsaw (winter, UTC+1).
  assert.equal(rowDay("2026-12-11T23:30:00Z").day, "2026-12-12");
  assert.equal(rowDay("2026-12-11T23:30:00Z").weekend, true);
  assert.equal(rowDay("2026-12-11T22:59:59Z").day, "2026-12-11");
  // Summer time (UTC+2): 22:30 UTC on Sunday is Monday in Warsaw.
  assert.equal(rowDay("2026-06-14T22:30:00Z").day, "2026-06-15");
  assert.equal(rowDay("2026-06-14T22:30:00Z").weekend, false);
});

test("invalid or missing days are not invented", () => {
  for (const value of [null, undefined, "", "2026-02-30", "not a date"]) assert.equal(rowDay(value), null);
});

test("a missing distance is visible and never becomes zero", () => {
  assert.equal(formatDistance(12.5), "12,5 km");
  assert.equal(formatDistance(0), "0 km");
  assert.equal(formatDistance(null), "Brak dystansu");
  assert.equal(formatDistance(undefined), "Brak dystansu");
  assert.equal(formatDistance(Number.NaN), "Brak dystansu");
});

test("missing driver and purpose are named, overlapping gaps are both listed", () => {
  assert.deepEqual(missingDetails({ driver: "Jan", purpose: "Serwis" }), []);
  assert.deepEqual(missingDetails({ driver: null, purpose: "Serwis" }), ["Brak kierowcy"]);
  assert.deepEqual(missingDetails({ driver: "Jan", purpose: "  " }), ["Brak celu"]);
  assert.deepEqual(missingDetails({}), ["Brak celu", "Brak kierowcy"]);
});
