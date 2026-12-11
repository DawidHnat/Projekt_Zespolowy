export type ProjectedVehicle = { id: string; x: number; y: number };
// This is a click hit area, not clustering: every marker stays on the map.
export function vehiclesAtPoint(
  vehicles: ProjectedVehicle[],
  point: { x: number; y: number },
  radius = 18,
) {
  return vehicles
    .filter((v) => Math.hypot(v.x - point.x, v.y - point.y) <= radius)
    .map((v) => v.id);
}

// Overscan keeps markers that are partially visible or about to enter the viewport.
export const MARKER_OVERSCAN = 96;

export function markerInViewport(
  point: { x: number; y: number },
  width: number,
  height: number,
  margin = MARKER_OVERSCAN,
) {
  return Number.isFinite(point.x) && Number.isFinite(point.y) &&
    width > 0 && height > 0 &&
    point.x >= -margin && point.x <= width + margin &&
    point.y >= -margin && point.y <= height + margin;
}

// Mapbox may show a neighbouring copy of the world after crossing the antimeridian.
export function nearestWorldLongitude(longitude: number, center: number) {
  return longitude + 360 * Math.round((center - longitude) / 360);
}
