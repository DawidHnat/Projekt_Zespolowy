import test from "node:test";
import assert from "node:assert/strict";
import {
  buildFleetReportCsvUrl,
  buildFleetReportQuery,
  formatReportDistance,
  formatReportDuration,
} from "../src/features/analytics/model/fleet-report.ts";

test("buildFleetReportQuery and CSV URL stay consistent with active filters without pagination in CSV", () => {
  const params = {
    fromDay: "2026-12-01",
    through: "2026-12-15",
    vehicleId: "11111111-1111-4111-8111-111111111111",
    driverId: "22222222-2222-4222-8222-222222222222",
    sort: "trip_count",
    order: "asc",
    page: 3,
    pageSize: 10,
  };
  const qs = buildFleetReportQuery(params, true);
  assert.match(qs, /from_day=2026-12-01/);
  assert.match(qs, /through=2026-12-15/);
  assert.match(qs, /vehicle_id=11111111-1111-4111-8111-111111111111/);
  assert.match(qs, /driver_id=22222222-2222-4222-8222-222222222222/);
  assert.match(qs, /page=3/);
  assert.match(qs, /page_size=10/);

  const csvUrl = buildFleetReportCsvUrl(params);
  assert.ok(csvUrl.startsWith("/api/v1/analytics/reports/fleet/export.csv?"));
  assert.match(csvUrl, /sort=trip_count/);
  assert.match(csvUrl, /order=asc/);
  assert.doesNotMatch(csvUrl, /page=/);
  assert.doesNotMatch(csvUrl, /page_size=/);
});

test("formatReportDistance and formatReportDuration preserve explicit missing-data state", () => {
  assert.equal(formatReportDistance(null), "Brak danych");
  assert.match(formatReportDistance(120.5), /120,5 km/);
  assert.equal(formatReportDuration(null), "Brak danych");
  assert.equal(formatReportDuration(90 * 60), "1 h 30 min");
  assert.equal(formatReportDuration(45 * 60), "45 min");
});
