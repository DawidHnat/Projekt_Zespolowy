// SCRUM-81: presentation helpers for one mileage-log row (used by SCRUM-62 now, SCRUM-71 later).
// A calendar date YYYY-MM-DD is a civil day and is never shifted through a time zone;
// a timestamp is read as the Europe/Warsaw day it started on.
import { calendarDate } from "../../../shared/components/calendar-date.ts";
import { warsawDay } from "./trip-day.ts";

const SHORT_DAYS = ["nd.", "pon.", "wt.", "śr.", "czw.", "pt.", "sob."] as const;
const LONG_DAYS = ["niedziela", "poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota"] as const;
const distanceFormat = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });

export type RowDay = {
  /** Civil day YYYY-MM-DD. */
  day: string;
  /** DD.MM.YYYY for display. */
  date: string;
  /** Polish weekday abbreviation, e.g. „pon.”. */
  weekday: string;
  /** Full Polish weekday name for screen readers and titles. */
  weekdayName: string;
  /** Saturday or Sunday: a label, not an error. */
  weekend: boolean;
};

/** Day of a row from a calendar date or an instant; null when the value is not a valid day. */
export function rowDay(value: string | null | undefined): RowDay | null {
  if (!value) return null;
  let day = value;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const instant = new Date(value);
    if (!Number.isFinite(instant.getTime())) return null;
    day = warsawDay(instant);
  }
  const civil = calendarDate(day);
  if (!civil) return null;
  const index = civil.getDay();
  return {
    day,
    date: day.split("-").reverse().join("."),
    weekday: SHORT_DAYS[index],
    weekdayName: LONG_DAYS[index],
    weekend: index === 0 || index === 6,
  };
}

/** Distance with its unit; a missing distance stays visibly missing, never „0 km”. */
export function formatDistance(km: number | null | undefined): string {
  return typeof km === "number" && Number.isFinite(km) ? `${distanceFormat.format(km)} km` : "Brak dystansu";
}

/** Named gaps of a row, in a stable order; an empty list means nothing is missing. */
export function missingDetails(row: { driver?: string | null; purpose?: string | null }): string[] {
  const missing: string[] = [];
  if (!row.purpose?.trim()) missing.push("Brak celu");
  if (!row.driver?.trim()) missing.push("Brak kierowcy");
  return missing;
}
