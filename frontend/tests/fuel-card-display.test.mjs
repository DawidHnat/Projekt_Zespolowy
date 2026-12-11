import test from "node:test";
import assert from "node:assert/strict";
import { cardDisplay } from "../src/features/fuel-cards/model/card-display.ts";
test("card preview masks number and preserves leading zeroes", () => {
  const result = cardDisplay({ kind: "vehicle", status: "active", lastFour: "0012", expiresOn: "2028-02-29" });
  assert.equal(result.number, "•••• •••• •••• 0012"); assert.equal(result.name, "Karta paliwowa"); assert.ok(result.validity.includes("2028"));
});
test("invalid ending and date remain explicit, with no passthrough of unknown fields", () => {
  const unexpected = String(Math.floor(Math.random()*1e12));
  const result = cardDisplay({ kind:"canister", status:"blocked", lastFour:"1234567890123456", expiresOn:"2027-02-29", pin:unexpected, fullNumber:unexpected });
  assert.equal(result.number,"Brak końcówki numeru"); assert.equal(result.validity,"Brak daty ważności"); assert.equal(Object.keys(result).length,7); assert.ok(!JSON.stringify(result).includes(unexpected));
});
