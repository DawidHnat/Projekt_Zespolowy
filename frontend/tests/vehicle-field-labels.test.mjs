import { test } from "node:test";
import assert from "node:assert/strict";
import { readableVehicleField } from "../src/features/fleet/model/vehicle-field-labels.ts";

test("vehicle source values remain readable without inventing missing data", () => {
  assert.equal(readableVehicleField("name", "????"), null);
  assert.equal(readableVehicleField("make", null), null);
  assert.equal(readableVehicleField("vehicle_type", "heavyweight_truck_trailer"), "Zestaw ciężarowy");
  assert.equal(readableVehicleField("vehicle_type", "typ własny"), "typ własny");
  assert.equal(readableVehicleField("fuel_type", "diesel"), "Olej napędowy");
  assert.equal(readableVehicleField("name", "  Auto 12  "), "Auto 12");
});
