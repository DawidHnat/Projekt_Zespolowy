import { test } from "node:test";
import assert from "node:assert/strict";
import {
  advanceSessionVersion,
  api,
  onSessionExpired,
  validCorrelationId,
} from "../src/shared/api/client.ts";
import {
  fleetPollInterval,
  measurementLabel,
  positionCoordinates,
  positionTime,
  updateTime,
} from "../src/features/fleet/model/types.ts";

test("API uses same-origin cookies and never reflects provider errors", async () => {
  const saved = globalThis.fetch;
  try {
    globalThis.fetch = async (url, options) => {
      assert.equal(url, "/api/v1/fleet/vehicles");
      assert.equal(options.credentials, "same-origin");
      return new Response(
        JSON.stringify({
          error: {
            code: "DATABASE_UNAVAILABLE",
            message: "secret-connection-details",
          },
        }),
        { status: 503 },
      );
    };
    await assert.rejects(
      api("/fleet/vehicles"),
      (e) => e.status === 503 && !e.message.includes("secret"),
    );
  } finally {
    globalThis.fetch = saved;
  }
});
test("401 clears authenticated state while invalid login does not broadcast expiration", async () => {
  const saved = globalThis.fetch;
  let calls = 0;
  const remove = onSessionExpired(() => calls++);
  try {
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ error: { code: "INVALID_CREDENTIALS" } }), {
        status: 401,
      });
    await assert.rejects(api("/auth/login", {}, false));
    assert.equal(calls, 0);
    await assert.rejects(api("/fleet/map"));
    assert.equal(calls, 1);
    remove();
    await assert.rejects(api("/fleet/map"));
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = saved;
    remove();
  }
});
test("API rejects external paths and timestamps use Warsaw DST", async () => {
  await assert.rejects(api("//other.example/path"));
  assert.match(positionTime("2026-01-10T12:00:00Z"), /13:00/);
  assert.match(positionTime("2026-07-10T12:00:00Z"), /14:00/);
  assert.equal(positionTime(null), "Brak pomiaru");
  assert.match(updateTime("2026-07-10T12:00:00Z"), /2026/);
  assert.equal(updateTime(null), "Brak udanej synchronizacji");
  assert.equal(positionCoordinates(0, 0), "0.00000, 0.00000");
  assert.equal(positionCoordinates(null, 20), "Brak GPS");
  assert.equal(measurementLabel(null, "km"), "Brak danych");
  assert.equal(measurementLabel(0, "km/h", 0), "0 km/h");
  assert.equal(fleetPollInterval("30000"), 30000);
  assert.equal(fleetPollInterval("9000"), 10000);
  assert.equal(fleetPollInterval(undefined), 10000);
});

test("a late 401 cannot expire a newer session, while current 401 still notifies", async () => {
  const saved = globalThis.fetch;
  let calls = 0;
  const remove = onSessionExpired(() => calls++);
  try {
    let respond;
    globalThis.fetch = () => new Promise(resolve => { respond = resolve; });
    const oldRequest = api("/fleet/map");
    advanceSessionVersion();
    const unauthorized = () => new Response('{"error":{"code":"UNAUTHENTICATED"}}', { status: 401 });
    respond(unauthorized());
    await assert.rejects(oldRequest, error => error.status === 401);
    assert.equal(calls, 0);
    globalThis.fetch = async () => unauthorized();
    await assert.rejects(api("/fleet/map"), error => error.status === 401);
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = saved;
    remove();
  }
});

test("a canceled request cannot broadcast a late session expiration", async () => {
  const saved = globalThis.fetch;
  let calls = 0;
  const remove = onSessionExpired(() => calls++);
  try {
    const controller = new AbortController();
    globalThis.fetch = async () => {
      controller.abort();
      return new Response('{"error":{"code":"UNAUTHENTICATED"}}', { status: 401 });
    };
    await assert.rejects(api("/fleet/map", { signal: controller.signal }));
    assert.equal(calls, 0);
  } finally {
    globalThis.fetch = saved;
    remove();
  }
});

test("SCRUM-114: bounded X-Correlation-ID surfaces on 5xx errors and rejects unsafe headers", async () => {
  assert.equal(validCorrelationId("corr-2026_11_25.ok"), "corr-2026_11_25.ok");
  assert.equal(validCorrelationId("short"), null);
  assert.equal(validCorrelationId("x".repeat(65)), null);
  assert.equal(validCorrelationId("bad space"), null);

  const saved = globalThis.fetch;
  try {
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "DATABASE_UNAVAILABLE",
            message: "internal",
            correlation_id: "0123456789abcdef0123456789abcdef",
          },
        }),
        {
          status: 503,
          headers: { "X-Correlation-ID": "0123456789abcdef0123456789abcdef" },
        },
      );
    await assert.rejects(
      api("/fleet/vehicles"),
      (err) =>
        err.correlationId === "0123456789abcdef0123456789abcdef" &&
        err.message.includes("ID zgłoszenia: 0123456789abcdef0123456789abcdef"),
    );
  } finally {
    globalThis.fetch = saved;
  }
});

test("SCRUM-88 integration: field validation and error references survive together", async () => {
  const saved = globalThis.fetch;
  const id = "0123456789abcdef0123456789abcdef";
  const fields = { license_plate: "Podaj inny numer rejestracyjny." };
  try {
    for (const status of [422, 503]) {
      globalThis.fetch = async () => new Response(JSON.stringify({
        error: { code: "VALIDATION_ERROR", fields, correlation_id: id },
      }), { status });
      await assert.rejects(api("/fleet/vehicles"), error => {
        assert.deepEqual(error.fields, fields);
        assert.equal(error.correlationId, id);
        assert.equal(error.message.includes(`ID zgłoszenia: ${id}`), status >= 500);
        return true;
      });
    }
  } finally {
    globalThis.fetch = saved;
  }
});
