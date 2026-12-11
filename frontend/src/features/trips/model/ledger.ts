// SCRUM-71: helpers of the monthly mileage log view.
import type { LedgerEntry } from "../../../shared/api/generated/contracts.ts";
import { warsawDay } from "./trip-day.ts";

export type LedgerSort = "order" | "newest" | "oldest" | "longest" | "shortest";
export const SORT_LABELS: Record<LedgerSort, string> = {
  order: "Kolejność",
  newest: "Najnowsze",
  oldest: "Najstarsze",
  longest: "Najdłuższe",
  shortest: "Najkrótsze",
};
export const MONTH_NAMES = [
  "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec",
  "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień",
];
export const MISSING_LABELS: Record<LedgerEntry["missing"][number], string> = {
  driver: "Brak kierowcy",
  purpose: "Brak celu",
  distance: "Brak długości",
};

/** Current Warsaw month as RRRR-MM. */
export function currentMonth(now = new Date()): string {
  return warsawDay(now).slice(0, 7);
}

export function monthValue(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

/** Years offered in the picker: a few back, never future years past the current one. */
export function yearOptions(current: number, back = 4): number[] {
  return Array.from({ length: back + 1 }, (_, index) => current - index);
}

/**
 * Google Maps directions between the two named places. They are directions, not the
 * historical track; without both places there is no link (no invented route).
 */
export function directionsUrl(start: string | null, end: string | null): string | null {
  if (!start?.trim() || !end?.trim()) return null;
  const params = new URLSearchParams({ api: "1", origin: start.trim(), destination: end.trim(), travelmode: "driving" });
  return `https://www.google.com/maps/dir/?${params}`;
}

/** Distance input "12,5" or "12.5" -> "12.5"; empty -> null; anything else -> undefined (invalid). */
export function parseDistance(value: string): string | null | undefined {
  const text = value.trim().replace(",", ".");
  if (!text) return null;
  if (!/^\d{1,8}(\.\d{1,3})?$/.test(text)) return undefined;
  return text;
}

export function validTime(value: string): boolean {
  return value === "" || /^([01]\d|2[0-3]):[0-5]\d$/.test(value);
}

/** Field draft of the editor; strings keep what the user typed. */
export type EntryDraft = {
  day: string;
  start_time: string;
  end_time: string;
  vehicle: { id: string; name: string } | null;
  start_label: string;
  end_label: string;
  distance: string;
  driver: { id: string; name: string } | null;
  purpose: string;
  description: string;
};

const clock = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", hour: "2-digit", minute: "2-digit" });

export function draftFromEntry(entry: LedgerEntry): EntryDraft {
  const manual = entry.origin === "manual";
  // For a WEBFLEET trip the editable labels/distance are the corrections over the source.
  const corrected = (value: string | null, raw: string | null | undefined) =>
    manual ? value ?? "" : value !== raw ? value ?? "" : "";
  return {
    day: entry.day,
    // Without a given start time the API keeps 00:00 only as a placeholder of the day.
    start_time: entry.start_time_known === false ? "" : clock.format(new Date(entry.start_at)),
    end_time: entry.end_at ? clock.format(new Date(entry.end_at)) : "",
    vehicle: { id: entry.vehicle.id, name: entry.vehicle.name },
    start_label: corrected(entry.start_label, entry.source?.start_address),
    end_label: corrected(entry.end_label, entry.source?.end_address),
    distance: manual
      ? entry.distance_km === null ? "" : String(entry.distance_km)
      : entry.distance_km !== entry.source?.distance_km && entry.distance_km !== null ? String(entry.distance_km) : "",
    driver: entry.driver ? { id: entry.driver.id, name: entry.driver.display_name } : null,
    purpose: entry.purpose ?? "",
    description: entry.description ?? "",
  };
}

export function emptyDraft(day: string): EntryDraft {
  return {
    day, start_time: "", end_time: "", vehicle: null, start_label: "", end_label: "",
    distance: "", driver: null, purpose: "", description: "",
  };
}

/** First problem of the draft, in the order of the form, or an empty string. */
export function draftError(draft: EntryDraft, manual: boolean): string {
  if (manual && !draft.day) return "Wybierz datę przejazdu.";
  if (manual && !draft.vehicle) return "Wybierz pojazd.";
  if (!validTime(draft.start_time) || !validTime(draft.end_time)) return "Podaj godzinę w formacie GG:MM.";
  if (draft.start_time && draft.end_time && draft.end_time < draft.start_time)
    return "Koniec przejazdu nie może być przed początkiem.";
  if (parseDistance(draft.distance) === undefined) return "Długość podaj w kilometrach, np. 12,5 (do 3 miejsc po przecinku).";
  return "";
}

const messages: Record<string, string> = {
  VERSION_CONFLICT: "Ktoś zmienił ten wpis w międzyczasie. Wczytaj bieżącą wersję — Twoje pola zostają w formularzu.",
  ENTRY_EXCLUDED: "Wpis jest wyłączony z ewidencji. Najpierw go przywróć.",
  SOURCE_FIELD_READ_ONLY: "Data, godziny i pojazd przejazdu WEBFLEET pochodzą ze źródła i nie podlegają edycji.",
  REASON_REQUIRED: "Podaj powód wyłączenia wpisu.",
  STATE_UNCHANGED: "Wpis ma już ten stan.",
  LICENSE_INCOMPATIBLE: "Wybrany kierowca nie ma wymaganej kategorii prawa jazdy dla tego pojazdu.",
  VEHICLE_ARCHIVED: "Pojazd jest w archiwum. Wybierz inny albo przywróć pojazd.",
  NOT_FOUND: "Wpis, pojazd lub kierowca już nie istnieje. Odśwież listę.",
  FORBIDDEN: "Nie masz uprawnień do zmiany ewidencji.",
  VALIDATION_ERROR: "Sprawdź pola formularza.",
};

export function ledgerErrorMessage(code: string | undefined, fallback: string): string {
  return (code && messages[code]) || fallback;
}

// SCRUM-72: shared order of one vehicle in one month.
export type ReorderContext = { canEdit: boolean; vehicle: boolean; sort: LedgerSort; excludedView: boolean };

/** Whether entries can be moved, and a short reason shown to editors when not. */
export function reorderState(context: ReorderContext): { enabled: boolean; hint: string } {
  if (!context.canEdit) return { enabled: false, hint: "" };
  if (context.excludedView) return { enabled: false, hint: "Kolejność ustawiasz w widoku aktywnych wpisów." };
  if (!context.vehicle) return { enabled: false, hint: "Wybierz pojazd, aby ustawić kolejność jego tras." };
  if (context.sort !== "order") return { enabled: false, hint: "Zmiana kolejności działa w sortowaniu „Kolejność”." };
  return {
    enabled: true,
    hint: "Przeciągnij wpis albo użyj przycisków Wyżej/Niżej. Kolejność nie zmienia godzin ani długości.",
  };
}

/** Upper half of the target row drops before it, lower half after it. */
export function dropPlace(pointerY: number, top: number, height: number): "before" | "after" {
  return pointerY < top + height / 2 ? "before" : "after";
}

const orderMessages: Record<string, string> = {
  VERSION_CONFLICT: "Kolejność zmienił w międzyczasie ktoś inny. Lista została odświeżona — przesuń wpis ponownie.",
  STATE_UNCHANGED: "Wpis jest już na skraju listy.",
  ENTRY_EXCLUDED: "Wyłączony wpis zachowuje swoje miejsce. Najpierw go przywróć.",
  FORBIDDEN: "Nie masz uprawnień do zmiany kolejności.",
};

export function orderErrorMessage(code: string | undefined, fallback: string): string {
  return (code && orderMessages[code]) || fallback;
}
