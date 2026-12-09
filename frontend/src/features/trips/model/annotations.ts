import { validTripDay } from "./trip-day.ts";
import { withErrorReference } from "../../../shared/api/error-reference.ts";

import type { Annotation } from "../../../shared/api/generated/contracts";
export type { Annotation, Trip, TripList } from "../../../shared/api/generated/contracts";
export type AnnotationDraft = {
  purpose: string;
  description: string;
  driver_id?: string;
};

export const annotationDraft = (value: Annotation): AnnotationDraft => ({
  purpose: value.purpose ?? "",
  description: value.description ?? "",
  ...(value.driver_id ? { driver_id: value.driver_id } : {}),
});
export function annotationValidation(draft: AnnotationDraft): string | null {
  if (Array.from(draft.purpose).length > 200) return "Cel może mieć najwyżej 200 znaków.";
  if (Array.from(draft.description).length > 2000) return "Opis może mieć najwyżej 2000 znaków.";
  if (/[\r\n]/.test(draft.purpose)) return "Cel wpisz w jednym wierszu.";
  if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(draft.purpose + draft.description))
    return "Usuń niedozwolone znaki z notatki.";
  return null;
}

const offsetFormat = new Intl.DateTimeFormat("en-US", {
  timeZone: "Europe/Warsaw", timeZoneName: "longOffset",
});
function midnightUtc(day: string): string {
  const wall = Date.parse(`${day}T00:00:00Z`);
  let instant = wall;
  for (let i = 0; i < 3; i++) {
    const offset = offsetFormat.formatToParts(new Date(instant)).find(p => p.type === "timeZoneName")!.value;
    const match = /^GMT([+-])(\d\d):(\d\d)(?::(\d\d))?$/.exec(offset);
    if (!match) throw new Error("Nie można ustalić polskiej strefy czasu.");
    const seconds = (Number(match[2]) * 3600 + Number(match[3]) * 60 + Number(match[4] ?? 0)) * (match[1] === "+" ? 1 : -1);
    const next = wall - seconds * 1000;
    if (next === instant) break;
    instant = next;
  }
  return new Date(instant).toISOString();
}
export function tripDayRange(day: string): { from: string; to: string } {
  if (!validTripDay(day)) throw new Error("Niepoprawna data.");
  const following = new Date(`${day}T12:00:00Z`);
  following.setUTCDate(following.getUTCDate() + 1);
  return { from: midnightUtc(day), to: midnightUtc(following.toISOString().slice(0, 10)) };
}
export function tripWindowQuery(day: string, through = day): URLSearchParams {
  return new URLSearchParams({ from: tripDayRange(day).from, to: tripDayRange(through).to });
}

export function tripListPath(
  vehicleId: string | null, day: string, page: number, pageSize: number, through = day,
): string {
  const query = tripWindowQuery(day, through);
  if (vehicleId) query.set("vehicle_id", vehicleId);
  query.set("page", String(page));
  query.set("page_size", String(pageSize));
  return `/trips?${query}`;
}

const tripTimeFormat = new Intl.DateTimeFormat("pl-PL", {
  timeZone: "Europe/Warsaw", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
});
export const tripTime = (value: string) => tripTimeFormat.format(new Date(value));
export function annotationError(error: unknown): string {
  const code = error && typeof error === "object" && "code" in error ? error.code : null;
  if (code === "LICENSE_INCOMPATIBLE") return "Wybrany kierowca nie posiada wymaganej kategorii prawa jazdy dla tego pojazdu. Wybór został zablokowany.";
  if (code === "VERSION_CONFLICT") return "Ktoś zmienił tę notatkę. Twój tekst pozostał w formularzu. Sprawdź bieżącą wersję przed ponownym zapisem.";
  if (code === "FORBIDDEN") return "Nie masz uprawnień do zapisu. Twój tekst pozostał w formularzu.";
  if (code === "VALIDATION_ERROR") return "Sprawdź cel i opis. Twój tekst pozostał w formularzu.";
  if (code === "NOT_FOUND") return "Ten przejazd nie jest już dostępny. Twój tekst pozostał w formularzu.";
  return withErrorReference("Nie udało się potwierdzić zapisu. Twój tekst pozostał w formularzu. Spróbuj ponownie.", error);
}
