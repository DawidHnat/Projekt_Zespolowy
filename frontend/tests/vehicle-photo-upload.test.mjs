import { test } from "node:test";
import assert from "node:assert/strict";
import { prepareVehiclePhotoUpload } from "../src/features/fleet/model/vehicle-photo.ts";

test("vehicle upload matches the actual canvas format, including Safari's PNG fallback", async (t) => {
  let encodedType = "image/png";
  let closed = 0;
  const previousBitmap = globalThis.createImageBitmap;
  globalThis.createImageBitmap = async () => ({
    width: 1500, height: 1000, close() { closed++; },
  });
  const previous = globalThis.document;
  globalThis.document = {
    createElement() {
      return {
        getContext: () => ({ fillRect() {}, drawImage() {} }),
        toBlob: callback => callback(new Blob(["fresh encoded image"], { type: encodedType })),
      };
    },
  };
  t.after(() => {
    if (previousBitmap === undefined) delete globalThis.createImageBitmap;
    else globalThis.createImageBitmap = previousBitmap;
    if (previous === undefined) delete globalThis.document;
    else globalThis.document = previous;
  });
  for (const inputType of ["image/jpeg", "image/png", "image/webp"]) {
    for (const [type, extension] of [["image/png", "png"], ["image/webp", "webp"], ["image/jpeg", "jpg"]]) {
      encodedType = type;
      const form = await prepareVehiclePhotoUpload(new File(["original metadata"], "original.jpeg", { type: inputType }));
      const image = form.get("file");
      assert.equal(image.type, type);
      assert.equal(image.name, `zdjecie.${extension}`);
      assert.equal(await image.text(), "fresh encoded image");
    }
  }
  assert.equal(closed, 9);
  encodedType = "image/gif";
  await assert.rejects(prepareVehiclePhotoUpload(new File(["x"], "x.jpg", { type: "image/jpeg" })), /Nie udało się przygotować/);
  assert.equal(closed, 10);
});
