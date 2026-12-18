import test from "node:test";
import assert from "node:assert/strict";
import {
  flattenSearchHits,
  isLatestSearch,
  normalizeSearchQuery,
} from "../src/shared/api/global-search.ts";

test("SCRUM-86: normalizes queries and guards against stale search responses", () => {
  assert.equal(normalizeSearchQuery("  GD   86001 "), "GD 86001");
  assert.equal(isLatestSearch(2, 3), false);
  assert.equal(isLatestSearch(3, 3), true);
});

test("SCRUM-86: flattens grouped vehicles, drivers and cards into distinguishable hits", () => {
  const hits = flattenSearchHits({
    query: "a",
    vehicles: [{ id: "v1", name: "Auto 1", license_plate: "GD 1" }],
    drivers: [{ id: "d1", first_name: "Jan", last_name: "A", active: true }],
    cards: [{ id: "c1", label: "ORLEN 1", operator: "ORLEN", last4: "1234" }],
    cards_available: true,
  });
  assert.equal(hits.length, 3);
  assert.deepEqual(
    hits.map((h) => [h.group, h.subtitle]),
    [
      ["vehicles", "GD 1"],
      ["drivers", "Aktywny kierowca"],
      ["cards", "ORLEN · •••• 1234"],
    ],
  );
});

test("SCRUM-223: identical card labels can be distinguished and missing endings stay explicit", () => {
  const hits = flattenSearchHits({
    query: "test", vehicles: [], drivers: [], cards_available: true,
    cards: ["a", "b", "c"].map(id => ({
      id, label: "Test", operator: "MOL", last4: id === "c" ? null : "0012",
    })),
  });
  assert.ok(hits.every(hit => hit.href === "#fuel-cards"));
  assert.notEqual(hits[0].subtitle, hits[1].subtitle);
  assert.equal(hits[2].subtitle, "MOL · Brak końcówki");
});
