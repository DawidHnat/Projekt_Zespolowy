import test from "node:test";
import assert from "node:assert/strict";
import {
  defaultFuelLayout,
  moveFuelCard,
  validFuelLayout,
} from "../src/features/fuel-cards/model/layout.ts";
test("fuel profiles have independent defaults and reject invalid cloud dimensions/ids", () => {
  const layout = defaultFuelLayout();
  assert.ok(validFuelLayout(layout));
  layout.desktop.view = "list";
  assert.equal(layout.compact.view, "list");
  layout.desktop.sizes["not-a-card"] = "large";
  assert.equal(validFuelLayout(layout), false);
  assert.equal(
    validFuelLayout({
      ...defaultFuelLayout(),
      compact: { ...defaultFuelLayout().compact, columns: 4 },
    }),
    false,
  );
  assert.equal(validFuelLayout(null), false);
});

test("dragging moves only visible slots, preserving filtered cards and other pages", () => {
  const order = ["first", "a", "hidden", "b", "c", "last"];
  const visible = ["a", "b", "c"];
  assert.deepEqual(moveFuelCard(order, visible, "c", "a"), ["first", "c", "hidden", "a", "b", "last"]);
  assert.deepEqual(moveFuelCard(order, visible, "a", "c"), ["first", "b", "hidden", "c", "a", "last"]);
  assert.equal(moveFuelCard(order, visible, "a", "hidden"), order);
});
