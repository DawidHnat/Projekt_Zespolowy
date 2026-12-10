import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../src/shared/api/client.ts";
import {
  dictionaryError,
  dictionaryValidation,
  filterActivePurposes,
} from "../src/features/trips/model/dictionary.ts";

test("SCRUM-90: validates required single-line names and optional addresses", () => {
  assert.equal(dictionaryValidation("   "), "Podaj nazwę wpisu.");
  assert.equal(dictionaryValidation("Linia 1\nLinia 2"), "Nazwa musi być jednowierszowa.");
  assert.equal(dictionaryValidation("Dostawa", "ul. Polna 1\nGdańsk"), "Adres musi być jednowierszowy.");
  assert.equal(dictionaryValidation("Dostawa do klienta", "ul. Portowa 12"), null);
});

test("SCRUM-90: filters only active purposes matching search query", () => {
  const entries = [
    { id: "1", kind: "purpose", name: "Dostawa do klienta", address: null, archived: false, archived_at: null, version: 1, updated_at: null },
    { id: "2", kind: "purpose", name: "Serwis (archiwum)", address: null, archived: true, archived_at: "2026-11-20T00:00:00Z", version: 2, updated_at: null },
    { id: "3", kind: "place", name: "Dostawa magazyn", address: "ul. 1", archived: false, archived_at: null, version: 1, updated_at: null },
  ];
  assert.deepEqual(filterActivePurposes(entries, "").map((e) => e.id), ["1"]);
  assert.deepEqual(filterActivePurposes(entries, "dostawa").map((e) => e.id), ["1"]);
  assert.deepEqual(filterActivePurposes(entries, "serwis"), []);
});

test("SCRUM-90: maps duplicate, conflict and permission errors cleanly", () => {
  assert.equal(
    dictionaryError(new ApiError(409, "DUPLICATE_ENTRY", "dup")),
    "Wpis o takiej nazwie już istnieje w słowniku.",
  );
  assert.equal(
    dictionaryError(new ApiError(409, "VERSION_CONFLICT", "conflict")),
    "Wpis został zmieniony przez inną osobę. Odśwież listę i spróbuj ponownie.",
  );
  assert.equal(
    dictionaryError(new ApiError(403, "FORBIDDEN", "no")),
    "Brak uprawnień do edycji słownika.",
  );
});
