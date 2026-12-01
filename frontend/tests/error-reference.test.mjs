import test from "node:test";
import assert from "node:assert/strict";
import { api } from "../src/shared/api/client.ts";
import { appendReference, splitReference, withErrorReference } from "../src/shared/api/error-reference.ts";
import { profileError } from "../src/features/auth/profile-model.ts";
import { annotationError } from "../src/features/trips/model/annotations.ts";

const id = "0123456789abcdef0123456789abcdef";
async function failure(status, { header, body, code = "DATABASE_UNAVAILABLE", text } = {}) {
  const saved = globalThis.fetch;
  globalThis.fetch = async () => new Response(text ?? JSON.stringify({ error: { code, message: "SQL https://x.example a@b.pl", correlation_id: body } }), {
    status, headers: header ? { "X-Correlation-ID": header } : {},
  });
  try { await api("/fleet/vehicles"); } catch (error) { return error; } finally { globalThis.fetch = saved; }
}

test("SCRUM-115: the client's ID survives to the screen's own text", async () => {
  const error = await failure(503, { header: id });
  assert.deepEqual(splitReference(error.message), { text: "Baza danych jest chwilowo niedostępna.", id });
  assert.equal(splitReference(withErrorReference("Własny tekst.", error)).id, id);
  assert.equal(splitReference(profileError(error)).id, id);
  assert.equal(splitReference(annotationError(error)).id, id);
  assert.equal(splitReference((await failure(500, { body: id })).message).id, id);
});
test("SCRUM-115: a missing or unsafe ID and other failures show no reference", async () => {
  for (const error of [
    await failure(503), await failure(503, { header: "short" }), await failure(503, { header: "a@b.pl/secret" }),
    await failure(502, { text: "<html>" }), await failure(422, { header: id, code: "VALIDATION_ERROR" }),
    await failure(503, { header: id, code: "SOURCE_UNAVAILABLE" }),
  ]) {
    assert.equal(splitReference(error.message).id, null);
    assert.equal(withErrorReference("Własny tekst.", error), "Własny tekst.");
    assert.doesNotMatch(error.message, /SQL|example|@/);
  }
  for (const error of [new TypeError("Failed to fetch"), null, "x", { status: 503, correlationId: "a b" }])
    assert.equal(withErrorReference("Własny tekst.", error), "Własny tekst.");
});
test("SCRUM-115: the reference is appended once and only at the end", () => {
  const text = appendReference("Błąd.", id);
  assert.equal(appendReference(text, id), text);
  assert.deepEqual(splitReference("Zwykły tekst (ID zgłoszenia: zły)"), { text: "Zwykły tekst (ID zgłoszenia: zły)", id: null });
  assert.equal(splitReference(`${text} dalej`).id, null);
});
