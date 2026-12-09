import { test } from "node:test";
import assert from "node:assert/strict";
import {
  fromPhotoState,
  notePhotoVersions,
  photoErrorMessage,
  photoStatusText,
  photoUrls,
  vehiclePhotoUrl,
} from "../src/features/fleet/model/vehicle-photo.ts";

const id = "11111111-1111-4111-8111-111111111111";

test("the shared photo address carries the server version for cache busting", () => {
  assert.equal(vehiclePhotoUrl(id, 3), `/api/v1/fleet/vehicles/${id}/photo/content?v=3`);
  assert.deepEqual(photoUrls({ [id]: { version: 0 } }), {});
  assert.deepEqual(photoUrls({ [id]: { version: 2, absent: true } }), {});
  assert.deepEqual(photoUrls({ [id]: { version: 2 } }), { [id]: vehiclePhotoUrl(id, 2) });
});

test("older list or map payloads never bring back a replaced or removed photo", () => {
  const removed = { [id]: fromPhotoState({ available: false, version: 4, status: "none" }) };
  assert.equal(notePhotoVersions(removed, [{ id, photo_version: 3 }]), removed);
  assert.equal(notePhotoVersions(removed, [{ id, photo_version: 4 }]), removed);
  assert.deepEqual(notePhotoVersions(removed, [{ id, photo_version: 5 }]), { [id]: { version: 5 } });
  assert.deepEqual(notePhotoVersions({}, [{ id }, { id: "x", photo_version: 1 }]), { x: { version: 1 } });
});

test("a batch of list and map payloads keeps the newest photo version in either order", () => {
  const known = { [id]: { version: 1 } };
  for (const versions of [[3, 0, 2], [0, 2, 3]]) {
    const seen = versions.map(photo_version => ({ id, photo_version }));
    assert.deepEqual(notePhotoVersions({}, seen), { [id]: { version: 3 } });
    assert.deepEqual(notePhotoVersions(known, seen), { [id]: { version: 3 } });
  }
  assert.deepEqual(known, { [id]: { version: 1 } });
});

test("photo states and refusals are explained without losing the previous photo", () => {
  assert.equal(photoStatusText(null), "");
  assert.equal(photoStatusText({ available: true, version: 1, status: "clean" }), "");
  assert.match(photoStatusText({ available: false, version: 0, status: "quarantined" }), /oczekuje na kontrolę/);
  assert.match(photoStatusText({ available: false, version: 0, status: "rejected" }), /odrzucone/);
  assert.match(photoStatusText({ available: false, version: 0, status: "scanner_unavailable" }), /niedostępna/);
  assert.match(photoErrorMessage("SCANNER_UNAVAILABLE", "x"), /Poprzednie zdjęcie zostało zachowane/);
  assert.match(photoErrorMessage("VEHICLE_ARCHIVED", "x"), /archiwum/);
  assert.equal(photoErrorMessage("UNKNOWN", "fallback"), "fallback");
});
