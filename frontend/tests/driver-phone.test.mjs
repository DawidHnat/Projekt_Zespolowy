import { test } from "node:test";
import assert from "node:assert/strict";
import { splitPhone, joinPhone, phoneError, formatPhone } from "../src/features/drivers/model/phone.ts";

test("driver phones preserve prefixes, group digits and accept international input", () => {
  assert.deepEqual(splitPhone(null), { prefix: "+48", number: "" });
  assert.equal(formatPhone("+48435322245"), "+48 435 322 245");
  assert.equal(formatPhone("+44 1234567890"), "+44 123 456 789 0");
  assert.equal(formatPhone("+420123456789"), "+420 123 456 789");
  assert.equal(joinPhone({ prefix: "+48", number: "435322245" }), "+48 435 322 245");
  assert.equal(phoneError({ prefix: "+48", number: "435 322 245" }), null);
  for (const phone of [{ prefix: "+48", number: "" }, { prefix: "48", number: "435322245" }, { prefix: "+48", number: "43532224" }, { prefix: "+44", number: "++48 1234" }]) assert.ok(phoneError(phone));
});
