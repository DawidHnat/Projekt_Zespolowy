import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../src/shared/api/client.ts";
import { authErrorMessage, CONNECTION_ERROR } from "../src/features/auth/auth-error.ts";
import { newPasswordValidation } from "../src/features/auth/profile-model.ts";

test("a network failure never reaches the user in its raw form", () => {
  for (const error of [new TypeError("Failed to fetch"), new Error("Load failed"), "x", null])
    assert.equal(authErrorMessage(error), CONNECTION_ERROR);
});
test("server messages stay unless the form has a more specific one", () => {
  const error = new ApiError(422, "VALIDATION_ERROR", "Ogólny komunikat");
  assert.equal(authErrorMessage(error), "Ogólny komunikat");
  assert.equal(authErrorMessage(error, { VALIDATION_ERROR: "Sprawdź adres." }), "Sprawdź adres.");
  assert.equal(authErrorMessage(error, { LAST_ADMIN: "x" }), "Ogólny komunikat");
  assert.equal(authErrorMessage(new ApiError(500, "toString", "Ogólny"), {}), "Ogólny");
});
test("new passwords are counted like on the server", () => {
  assert.match(newPasswordValidation("😀".repeat(6), "😀".repeat(6)), /12 znaków/);
  assert.equal(newPasswordValidation("😀".repeat(12), "😀".repeat(12)), null);
  assert.match(newPasswordValidation("x".repeat(1025), "x".repeat(1025)), /1024/);
  assert.match(newPasswordValidation("x".repeat(12), "y".repeat(12)), /zgodne/);
});
