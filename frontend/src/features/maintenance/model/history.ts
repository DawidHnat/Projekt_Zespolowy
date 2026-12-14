// SCRUM-92: helpers of the maintenance history of a vehicle (repairs, tyres, other, oil).
import type { MaintenanceEntry } from "../../../shared/api/generated/contracts.ts";

export type Category = MaintenanceEntry["category"];
export const CATEGORY_LABELS: Record<Category, string> = {
  repair: "Naprawa",
  tyres: "Opony",
  other: "Pozostałe",
  oil: "Wymiana oleju",
};
/** Categories a user may choose; oil entries come only from the oil change in Serwis. */
export const EDITABLE_CATEGORIES: Exclude<Category, "oil">[] = ["repair", "tyres", "other"];
/** Same list as the API; other codes are refused (PO to confirm the list). */
export const CURRENCIES = ["PLN", "EUR", "USD", "GBP", "CHF", "CZK", "SEK", "NOK", "DKK", "HUF"];

/** Calendar range of a year or of one month of it (month 1-12). */
export function periodRange(year: number, month: number | null): { from: string; through: string } {
  if (!month) return { from: `${year}-01-01`, through: `${year}-12-31` };
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const mm = String(month).padStart(2, "0");
  return { from: `${year}-${mm}-01`, through: `${year}-${mm}-${String(last).padStart(2, "0")}` };
}

/** "1 234,5" or "1234.50" -> "1234.50"; empty -> null; anything else -> undefined (invalid). */
export function parseAmount(value: string): string | null | undefined {
  const text = value.replace(/[\s ]/g, "").replace(",", ".");
  if (!text) return null;
  if (!/^\d{1,8}(\.\d{1,2})?$/.test(text)) return undefined;
  const [whole, fraction = ""] = text.split(".");
  return `${Number(whole)}.${fraction.padEnd(2, "0")}`;
}

/** "120 500,5" -> "120500.5"; empty -> null; invalid -> undefined. */
export function parseOdometer(value: string): string | null | undefined {
  const text = value.replace(/[\s ]/g, "").replace(",", ".");
  if (!text) return null;
  if (!/^\d{1,13}(\.\d)?$/.test(text)) return undefined;
  return text;
}

/** An amount in its own currency; currencies are never converted or added together. */
export function formatMoney(amount: string, currency: string): string {
  try {
    return new Intl.NumberFormat("pl-PL", { style: "currency", currency }).format(Number(amount));
  } catch {
    return `${amount.replace(".", ",")} ${currency}`;
  }
}

export type EntryDraft = {
  category: Category;
  performed_day: string;
  odometer: string;
  description: string;
  workshop: string;
  amount: string;
  currency: string;
};

export function emptyDraft(today: string): EntryDraft {
  return { category: "repair", performed_day: today, odometer: "", description: "", workshop: "", amount: "", currency: "PLN" };
}

export function draftFromEntry(entry: MaintenanceEntry): EntryDraft {
  return {
    category: entry.category,
    performed_day: entry.performed_day,
    odometer: entry.odometer_km === null ? "" : String(entry.odometer_km).replace(".", ","),
    description: entry.description,
    workshop: entry.workshop ?? "",
    amount: entry.amount === null ? "" : entry.amount.replace(".", ","),
    currency: entry.currency ?? "PLN",
  };
}

/** First problem of the draft in form order, or an empty string. */
export function draftError(draft: EntryDraft, today: string): string {
  if (!draft.performed_day) return "Wybierz datę wykonania.";
  if (draft.performed_day > today) return "Data wykonania nie może być w przyszłości.";
  if (parseOdometer(draft.odometer) === undefined) return "Przebieg podaj w kilometrach, np. 120 500.";
  if (!draft.description.trim()) return "Opisz, co zostało wykonane.";
  if (draft.description.trim().length > 2000) return "Opis może mieć najwyżej 2000 znaków.";
  if (draft.workshop.trim().length > 200) return "Nazwa warsztatu może mieć najwyżej 200 znaków.";
  const amount = parseAmount(draft.amount);
  if (amount === undefined) return "Kwotę podaj z najwyżej dwoma miejscami po przecinku, np. 450,50.";
  if (amount !== null && !CURRENCIES.includes(draft.currency.trim().toUpperCase()))
    return `Wybierz walutę z listy: ${CURRENCIES.join(", ")}.`;
  return "";
}

/** Request body: every field for a new entry, only the changed ones for a correction. */
export function entryBody(draft: EntryDraft, base: EntryDraft | null, oil: boolean): Record<string, unknown> {
  const amount = parseAmount(draft.amount) ?? null;
  const values: Record<string, unknown> = {
    category: draft.category,
    performed_day: draft.performed_day,
    odometer_km: parseOdometer(draft.odometer) ?? null,
    description: draft.description.trim(),
    workshop: draft.workshop.trim() || null,
    amount,
    currency: amount === null ? null : draft.currency.trim().toUpperCase(),
  };
  if (!base) return values;
  const before = entryBody(base, null, oil);
  const changed = Object.fromEntries(Object.entries(values).filter(([key, value]) => before[key] !== value));
  // The day, odometer and category of an oil entry come from Serwis and are never sent.
  if (oil) for (const key of ["category", "performed_day", "odometer_km"]) delete changed[key];
  return changed;
}

const messages: Record<string, string> = {
  VERSION_CONFLICT: "Ktoś zmienił ten wpis w międzyczasie. Wczytaj bieżącą wersję — Twoje pola zostają w formularzu.",
  ENTRY_ARCHIVED: "Wpis jest w archiwum. Najpierw go przywróć.",
  OIL_ENTRY_READ_ONLY: "Data i przebieg wymiany oleju pochodzą z modułu Serwis.",
  OIL_ENTRY_LINKED: "Wymiana oleju jest częścią historii Serwisu i nie trafia do archiwum.",
  CURRENCY_REQUIRED: "Kwota wymaga waluty, a waluta kwoty.",
  REASON_REQUIRED: "Podaj powód archiwizacji wpisu.",
  STATE_UNCHANGED: "Nic się nie zmieniło.",
  VEHICLE_ARCHIVED: "Pojazd jest w archiwum. Przywróć go przed dodaniem wpisu.",
  DOCUMENT_LIMIT_REACHED: "Wpis ma już najwięcej dozwolonych plików.",
  MALWARE_REJECTED: "Plik został odrzucony przez kontrolę bezpieczeństwa.",
  FILE_NOT_AVAILABLE: "Plik nie przeszedł jeszcze kontroli bezpieczeństwa.",
  FORBIDDEN: "Nie masz uprawnień do zmiany historii serwisu.",
  NOT_FOUND: "Wpis lub plik już nie istnieje. Odśwież listę.",
  VALIDATION_ERROR: "Sprawdź pola formularza.",
};

export function historyErrorMessage(code: string | undefined, fallback: string): string {
  return (code && messages[code]) || fallback;
}
