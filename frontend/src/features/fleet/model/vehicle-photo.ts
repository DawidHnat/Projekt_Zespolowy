// SCRUM-57/59: one shared vehicle photo kept by the API (no local browser copy).
import { prepareLocalImage } from "../../../shared/media/local-image.ts";

/** Canvas may return PNG when WebP encoding is unavailable (notably Safari). */
export async function prepareVehiclePhotoUpload(file: File): Promise<FormData> {
  const image = await prepareLocalImage(file, 1024);
  const extension = {
    "image/webp": "webp",
    "image/png": "png",
    "image/jpeg": "jpg",
  }[image.blob.type];
  if (!extension) throw new Error("Nie udało się przygotować zdjęcia JPG, PNG lub WebP.");
  const body = new FormData();
  body.append("file", image.blob, `zdjecie.${extension}`);
  return body;
}

export type PhotoKnowledge = { version: number; absent?: boolean };
export type PhotoState = {
  available: boolean; version: number; status: string; code?: string | null;
};

/** Address of the private photo; the version busts the browser cache after a change. */
export function vehiclePhotoUrl(id: string, version: number): string {
  return `/api/v1/fleet/vehicles/${encodeURIComponent(id)}/photo/content?v=${version}`;
}

/**
 * Merge versions seen in API payloads. The version only grows, so an older payload
 * (a slower list or map read) never brings back a removed or replaced photo.
 */
export function notePhotoVersions(
  known: Record<string, PhotoKnowledge>,
  seen: Array<{ id: string; photo_version?: number }>,
): Record<string, PhotoKnowledge> {
  let next = known;
  for (const { id, photo_version: version } of seen) {
    if (typeof version !== "number") continue;
    const current = next[id];
    if (current && current.version >= version) continue;
    if (next === known) next = { ...known };
    next[id] = { version };
  }
  return next;
}

/** Shared photo addresses for tiles, details and map markers. */
export function photoUrls(known: Record<string, PhotoKnowledge>): Record<string, string> {
  const urls: Record<string, string> = {};
  for (const [id, item] of Object.entries(known))
    if (item.version > 0 && !item.absent) urls[id] = vehiclePhotoUrl(id, item.version);
  return urls;
}

/** Knowledge after the server answered with the photo state of one vehicle. */
export function fromPhotoState(state: PhotoState): PhotoKnowledge {
  return { version: state.version, absent: !state.available };
}

export function photoStatusText(state: PhotoState | null): string {
  if (!state || state.status === "none") return "";
  if (state.available) return "";
  if (state.status === "rejected") return "Zdjęcie zostało odrzucone przez kontrolę bezpieczeństwa.";
  if (state.status === "scanner_unavailable")
    return "Kontrola bezpieczeństwa jest niedostępna. Zdjęcie pokaże się po jej zakończeniu.";
  return "Zdjęcie oczekuje na kontrolę bezpieczeństwa i jeszcze nie jest widoczne.";
}

const photoMessages: Record<string, string> = {
  VEHICLE_ARCHIVED: "Pojazd jest w archiwum. Przywróć go przed zmianą zdjęcia.",
  SCANNER_UNAVAILABLE: "Kontrola bezpieczeństwa jest niedostępna. Poprzednie zdjęcie zostało zachowane.",
  FILE_QUARANTINED: "Nowe zdjęcie czeka na kontrolę bezpieczeństwa. Poprzednie zdjęcie zostało zachowane.",
  MALWARE_REJECTED: "Zdjęcie zostało odrzucone przez kontrolę bezpieczeństwa.",
  FILE_TOO_LARGE: "Zdjęcie przekracza dozwolony rozmiar.",
  IMAGE_DIMENSIONS_EXCEEDED: "Zdjęcie ma zbyt duże wymiary.",
  INVALID_FILE_FORMAT: "Plik nie jest poprawnym zdjęciem JPG, PNG lub WebP.",
  UNSAFE_FILE_CONTENT: "Plik zawiera niedozwoloną zawartość.",
  UPLOAD_STORAGE_UNCONFIGURED: "Magazyn plików nie jest skonfigurowany. Skontaktuj się z administratorem.",
  STORAGE_WRITE_FAILED: "Nie udało się zapisać zdjęcia. Spróbuj ponownie.",
  FORBIDDEN: "Nie masz uprawnień do zmiany zdjęcia.",
  NOT_FOUND: "Zdjęcie już nie istnieje. Odśwież widok.",
};

export function photoErrorMessage(code: string | undefined, fallback: string): string {
  return (code && photoMessages[code]) || fallback;
}
