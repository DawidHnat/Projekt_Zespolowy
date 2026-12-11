import { test } from "node:test";
import assert from "node:assert/strict";
import { markerInViewport, nearestWorldLongitude, MARKER_OVERSCAN, vehiclesAtPoint } from "../src/features/fleet/model/marker-model.ts";

test("viewport culling retains edge markers and rejects distant or invalid points", () => {
  const width = 390, height = 844, margin = MARKER_OVERSCAN;
  assert.equal(markerInViewport({x: -margin, y: 0}, width, height), true);
  assert.equal(markerInViewport({x: width + margin, y: height + margin}, width, height), true);
  assert.equal(markerInViewport({x: -margin - 1, y: 0}, width, height), false);
  assert.equal(markerInViewport({x: 0, y: height + margin + 1}, width, height), false);
  assert.equal(markerInViewport({x: NaN, y: 0}, width, height), false);
  assert.equal(markerInViewport({x: 0, y: 0}, 0, height), false);
});

test("nearest world copy is consistent around the antimeridian", () => {
  assert.equal(nearestWorldLongitude(-179, 179), 181);
  assert.equal(nearestWorldLongitude(179, -179), -181);
  assert.equal(nearestWorldLongitude(21, 20), 21);
});

test("synthetic 100/1000/10000 projected points retain only viewport candidates", () => {
  for (const size of [100, 1000, 10000]) {
    const points = Array.from({length: size}, (_, i) => ({id: String(i), x: i * 100, y: 100}));
    for (const width of [390, 1440]) {
      const candidates = points.filter(p => markerInViewport(p, width, 844));
      assert.equal(candidates.length, Math.min(size, Math.floor((width + MARKER_OVERSCAN) / 100) + 1));
      assert.equal(candidates[0].id, "0");
      assert.ok(candidates.length < size);
    }
  }
});

test("nearby vehicles remain separate choices, not clusters", () => {
  assert.deepEqual(vehiclesAtPoint([{id: "a", x: 10, y: 10}, {id: "b", x: 13, y: 12}, {id: "c", x: 90, y: 90}], {x: 10, y: 10}), ["a", "b"]);
});
