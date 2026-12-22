export type FleetReportSort =
  | "vehicle_name"
  | "distance_km"
  | "trip_count"
  | "driving_seconds"
  | "stop_seconds"
  | "active_days";

export type FleetReportOrder = "asc" | "desc";

export type FleetReportItem = {
  vehicle_id: string;
  vehicle_name: string;
  license_plate: string | null;
  distance_km: number | null;
  trip_count: number;
  driving_seconds: number | null;
  stop_seconds: number | null;
  active_days: number;
  missing_distance: number;
  drivers: string[];
};

export type FleetReportSummary = {
  total_vehicles: number;
  distance_km: number | null;
  trip_count: number;
  driving_seconds: number | null;
  stop_seconds: number | null;
  active_days: number;
  missing_distance: number;
};

export type FleetReportResponse = {
  timezone: string;
  from_day: string;
  through: string;
  filters: { vehicle_id: string | null; driver_id: string | null };
  sort: FleetReportSort;
  order: FleetReportOrder;
  page: number;
  page_size: number;
  total: number;
  summary: FleetReportSummary;
  items: FleetReportItem[];
};

export type FleetReportParams = {
  fromDay: string;
  through: string;
  vehicleId?: string | null;
  driverId?: string | null;
  sort?: FleetReportSort;
  order?: FleetReportOrder;
  page?: number;
  pageSize?: number;
};

export function buildFleetReportQuery(params: FleetReportParams, includePagination = true): string {
  const query = new URLSearchParams({
    from_day: params.fromDay,
    through: params.through,
    sort: params.sort ?? "distance_km",
    order: params.order ?? "desc",
  });
  if (params.vehicleId) query.set("vehicle_id", params.vehicleId);
  if (params.driverId) query.set("driver_id", params.driverId);
  if (includePagination) {
    query.set("page", String(params.page ?? 1));
    query.set("page_size", String(params.pageSize ?? 25));
  }
  return query.toString();
}

export function buildFleetReportCsvUrl(params: FleetReportParams): string {
  return `/api/v1/analytics/reports/fleet/export.csv?${buildFleetReportQuery(params, false)}`;
}

const distanceFormat = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });

export function formatReportDistance(km: number | null): string {
  return km === null ? "Brak danych" : `${distanceFormat.format(km)} km`;
}

export function formatReportDuration(seconds: number | null): string {
  if (seconds === null) return "Brak danych";
  const totalMinutes = Math.round(seconds / 60);
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  return hours > 0 ? `${hours} h ${mins} min` : `${mins} min`;
}
