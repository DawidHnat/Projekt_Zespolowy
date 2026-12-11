import * as mapboxgl from "mapbox-gl/esm";
import type { FleetFeature } from "../model/types";
import { statusLabels } from "../model/types";
import { markerInViewport, nearestWorldLongitude, vehiclesAtPoint } from "../model/marker-model";

export const VEHICLE_FALLBACK = `${import.meta.env.BASE_URL}brand/vehicle-fallback.svg`;

// Reconcile by stable vehicle ID; refreshes do not recreate markers or move the camera.
export class VehicleMarkers {
  private entries = new Map<
    string,
    {
      marker: mapboxgl.Marker;
      button: HTMLButtonElement;
      image: HTMLImageElement;
      label: HTMLSpanElement;
    }
  >();
  private features: FleetFeature[] = [];
  private editing = false;
  private photos: Record<string, string> = {};
  private selected: string | null = null;
  private cameraTimer: ReturnType<typeof setTimeout> | null = null;
  constructor(
    private map: mapboxgl.Map,
    private choose: (ids: string[]) => void,
  ) {
    map.on("move", this.scheduleCameraUpdate);
    map.on("moveend", this.cameraUpdate);
    map.on("resize", this.cameraUpdate);
  }
  private scheduleCameraUpdate = () => {
    if (this.cameraTimer !== null) return;
    this.cameraTimer = setTimeout(this.cameraUpdate, 100);
  };
  private cameraUpdate = () => {
    if (this.cameraTimer !== null) clearTimeout(this.cameraTimer);
    this.cameraTimer = null;
    this.reconcile(false);
  };
  private project(feature: FleetFeature) {
    const [longitude, latitude] = feature.geometry.coordinates;
    // Keep projection consistent with a marker on the nearest rendered world.
    const lng = this.map.getRenderWorldCopies()
      ? nearestWorldLongitude(longitude, this.map.getCenter().lng)
      : longitude;
    return this.map.project([lng, latitude]);
  }
  update(
    features: FleetFeature[],
    photos: Record<string, string>,
    selected: string | null,
    editing: boolean,
  ) {
    this.features = features;
    this.editing = editing;
    this.photos = photos;
    this.selected = selected;
    this.reconcile(true);
  }
  private reconcile(updateExisting: boolean) {
    const { clientWidth: width, clientHeight: height } = this.map.getContainer();
    const features = this.features.filter((feature) => {
      const id = feature.properties.id;
      // Preserve keyboard focus and the selected vehicle during camera transitions.
      if (id === this.selected || this.entries.get(id)?.button === document.activeElement)
        return true;
      return markerInViewport(this.project(feature), width, height);
    });
    const ids = new Set(features.map((f) => f.properties.id));
    const selected = this.selected;
    const photos = this.photos;
    const editing = this.editing;
    for (const [id, entry] of this.entries)
      if (!ids.has(id)) {
        entry.marker.remove();
        this.entries.delete(id);
      }
    for (const feature of features) {
      const { id, name, status } = feature.properties;
      let entry = this.entries.get(id);
      if (entry && !updateExisting) continue;
      if (!entry) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "fleet-map-marker";
        const image = document.createElement("img");
        image.alt = "";
        image.draggable = false;
        image.onerror = () => {
          if (image.getAttribute("src") !== VEHICLE_FALLBACK) {
            image.src = VEHICLE_FALLBACK;
            button.classList.remove("has-photo");
          }
        };
        const label = document.createElement("span");
        label.className = "fleet-marker-label";
        const statusDot = document.createElement("span");
        statusDot.className = "fleet-marker-status";
        statusDot.setAttribute("aria-hidden", "true");
        button.append(image, statusDot, label);
        button.onclick = (e) => {
          e.stopPropagation();
          if (this.editing) return;
          const current = this.features.find((f) => f.properties.id === id);
          if (!current) return;
          const point = this.project(current);
          const nearby = vehiclesAtPoint(
            this.features.filter((f) => this.entries.has(f.properties.id)).map((f) => ({
              id: f.properties.id,
              ...this.project(f),
            })),
            point,
          );
          this.choose(e.detail === 0 ? [id] : nearby);
        };
        entry = {
          marker: new mapboxgl.Marker({ element: button, anchor: "center" })
            .setLngLat(feature.geometry.coordinates)
            .addTo(this.map),
          button,
          image,
          label,
        };
        // Mapbox assigns role="img" to custom elements; retain native interaction semantics.
        button.setAttribute("role", "button");
        this.entries.set(id, entry);
      }
      entry.marker.setLngLat(feature.geometry.coordinates);
      entry.button.classList.remove(
        "marker-moving",
        "marker-stopped",
        "marker-offline",
        "marker-unknown",
      );
      entry.button.classList.add(`marker-${status}`);
      entry.button.classList.toggle("has-photo", Boolean(photos[id]));
      entry.button.classList.toggle("selected", selected === id);
      entry.button.style.zIndex = selected === id ? "2" : "1";
      entry.button.setAttribute(
        "aria-label",
        `Pojazd ${name} · ${statusLabels[status]}`,
      );
      entry.button.setAttribute("aria-pressed", String(selected === id));
      entry.button.disabled = editing;
      entry.label.textContent = name;
      const src = photos[id] || VEHICLE_FALLBACK;
      if (entry.image.getAttribute("src") !== src) entry.image.src = src;
    }
  }
  remove() {
    this.map.off("move", this.scheduleCameraUpdate);
    this.map.off("moveend", this.cameraUpdate);
    this.map.off("resize", this.cameraUpdate);
    if (this.cameraTimer !== null) clearTimeout(this.cameraTimer);
    this.cameraTimer = null;
    for (const entry of this.entries.values()) entry.marker.remove();
    this.entries.clear();
  }
}
