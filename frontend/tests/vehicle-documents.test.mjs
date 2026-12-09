import { test } from "node:test";
import assert from "node:assert/strict";
import { documentErrorMessage, documentFileError, documentStatus, documentTypeLabel, formatFileSize, replacementErrorMessage, termState, uploadName } from "../src/features/fleet/model/vehicle-documents.ts";

const limits = { max_file_bytes: 10 * 1024 * 1024, max_files_per_kind: 3 };
const file = (name, type, size = 100) => ({ name, type, size });

test("only PDF, JPG and PNG within the server limit are sent", () => {
  for (const [name, type] of [["a.pdf", "application/pdf"], ["A.JPEG", "image/jpeg"], ["polisa.ąę.png", "image/png"], ["bez-typu.pdf", ""]])
    assert.equal(documentFileError(file(name, type), limits), "");
  for (const [name, type] of [["a.svg", "image/svg+xml"], ["a.webp", "image/webp"], ["a.pdf", "text/html"], ["pdf", "application/pdf"], [".pdf", "application/pdf"]])
    assert.match(documentFileError(file(name, type), limits), /PDF, JPG lub PNG/);
  assert.match(documentFileError(file("a.pdf", "application/pdf", 0), limits), /pusty/);
  assert.equal(documentFileError(file("a.pdf", "application/pdf", limits.max_file_bytes), limits), "");
  assert.match(documentFileError(file("a.pdf", "application/pdf", limits.max_file_bytes + 1), limits), /10 MB/);
  assert.match(documentFileError(file(`${"a".repeat(117)}.pdf`, "application/pdf"), limits), /120 znaków/);
});
test("terms are calendar days: today is still valid", () => {
  assert.equal(termState(null, "2026-11-30"), "missing");
  assert.equal(termState("2026-02-30", "2026-11-30"), "missing");
  assert.equal(termState("2026-11-29", "2026-11-30"), "overdue");
  assert.equal(termState("2026-11-30", "2026-11-30"), "valid");
});
test("labels never present an unchecked file as available", () => {
  assert.equal(documentStatus({ status: "clean", available: true }), "Sprawdzony");
  assert.match(documentStatus({ status: "scanner_unavailable", available: false }), /zablokowane/);
  assert.match(documentStatus({ status: "quarantined", available: false }), /Oczekuje/);
  assert.match(documentStatus({ status: "clean", available: false }), /Oczekuje/);
  assert.equal(documentTypeLabel("image/jpeg"), "JPG");
  assert.equal(formatFileSize(1536), "1,5 KB");
  assert.equal(uploadName("żó.pdf"), "żó.pdf");
  assert.doesNotMatch(documentErrorMessage("SCANNER_UNAVAILABLE", "x"), /Poprzedni dokument/);
  assert.equal(documentErrorMessage("OTHER", "zapas"), "zapas");
});
test("only a known refusal promises that the replaced document was kept", () => {
  for (const code of ["SCANNER_UNAVAILABLE", "FILE_QUARANTINED", "MALWARE_REJECTED", "STORAGE_WRITE_FAILED", "UPLOAD_STORAGE_UNCONFIGURED", "INVALID_FILE_FORMAT"])
    assert.match(replacementErrorMessage(code), /Poprzedni dokument został zachowany/);
  for (const code of [undefined, "UNAVAILABLE", "DATABASE_UNAVAILABLE", "NOT_FOUND"])
    assert.doesNotMatch(replacementErrorMessage(code), /zachowany/);
});
