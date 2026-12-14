// SCRUM-69: labels and pure helpers of the deadline centre (inspection and OC dates).
import type { DeadlineCase, DeadlineCaseList } from "../../../shared/api/generated/contracts.ts";

export type DeadlineKind = DeadlineCase["kind"];
export type DeadlineUrgency = DeadlineCase["urgency"];
export type DeadlineState = DeadlineCase["state"];
export type DeadlineTile = "open" | "urgent" | "overdue" | "todo" | "most_urgent";
export type RingMode = "kind" | "urgency";
export type AlertPreferences = { hiddenTiles: DeadlineTile[]; ring: RingMode };

export const DEFAULT_ALERT_PREFERENCES: AlertPreferences = { hiddenTiles: [], ring: "urgency" };
export const TILES: DeadlineTile[] = ["open", "urgent", "overdue", "todo", "most_urgent"];
export const TILE_LABELS: Record<DeadlineTile, string> = {
  open: "Otwarte",
  urgent: "Pilne",
  overdue: "Po terminie",
  todo: "Do zrobienia",
  most_urgent: "Najpilniejsze",
};
export const KIND_LABELS: Record<DeadlineKind, string> = {
  inspection: "Badanie techniczne",
  insurance: "Polisa OC",
};
export const URGENCY_LABELS: Record<DeadlineUrgency, string> = {
  overdue: "Po terminie",
  today: "Dzisiaj",
  urgent: "Pilne",
  soon: "Wkrótce",
  later: "Później",
};
export const STATE_LABELS: Record<DeadlineState, string> = {
  open: "Aktywny",
  todo: "Do zrobienia",
  done: "Wykonany",
  closed: "Zamknięty",
};

/** Accepts only a known shape, so an old or edited stored value never breaks the page. */
export function normalizeAlertPreferences(value: unknown): AlertPreferences {
  if (!value || typeof value !== "object") return DEFAULT_ALERT_PREFERENCES;
  const item = value as Partial<AlertPreferences>;
  const hidden = Array.isArray(item.hiddenTiles)
    ? [...new Set(item.hiddenTiles.filter((tile): tile is DeadlineTile => TILES.includes(tile as DeadlineTile)))]
    : [];
  const ring = item.ring === "kind" || item.ring === "urgency" ? item.ring : DEFAULT_ALERT_PREFERENCES.ring;
  return { hiddenTiles: hidden, ring };
}

const plural = (count: number) =>
  ({ one: "dzień", few: "dni", many: "dni", other: "dnia" } as Record<string, string>)[new Intl.PluralRules("pl").select(count)];

/** Relative description of the due day of a case; today is not "overdue". */
export function dueText(daysLeft: number): string {
  if (daysLeft === 0) return "termin dzisiaj";
  if (daysLeft > 0) return `za ${daysLeft} ${plural(daysLeft)}`;
  const late = -daysLeft;
  return `${late} ${plural(late)} po terminie`;
}

/** DD.MM.YYYY of a calendar day, without time-zone shifts. */
export function displayDay(day: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(day) ? day.split("-").reverse().join(".") : day;
}

/** What happened to a finished case, so a handled overdue deadline is still visible as such. */
export function resolutionText(item: Pick<DeadlineCase, "state" | "resolution" | "new_due_on" | "reason">): string {
  if (item.state === "done" && item.resolution === "date_changed" && item.new_due_on)
    return `Rozwiązany zmianą terminu na ${displayDay(item.new_due_on)}`;
  if (item.state === "done") return `Obsłużony bez zmiany terminu${item.reason ? `: ${item.reason}` : ""}`;
  if (item.state === "closed") return `Zamknięty${item.reason ? `: ${item.reason}` : ""}`;
  return "";
}

export type RingSegment = { key: string; label: string; count: number; tone: string };

/** Ring parts from the whole filtered range of active cases (not the current page). */
export function ringSegments(summary: DeadlineCaseList["summary"], mode: RingMode): RingSegment[] {
  if (mode === "kind")
    return [
      { key: "inspection", label: KIND_LABELS.inspection, count: summary.by_kind.inspection, tone: "accent" },
      { key: "insurance", label: KIND_LABELS.insurance, count: summary.by_kind.insurance, tone: "success" },
    ];
  return [
    { key: "overdue", label: URGENCY_LABELS.overdue, count: summary.by_urgency.overdue, tone: "danger" },
    { key: "today", label: URGENCY_LABELS.today, count: summary.by_urgency.today, tone: "warning" },
    { key: "urgent", label: URGENCY_LABELS.urgent, count: summary.by_urgency.urgent, tone: "warning-soft" },
    { key: "soon", label: URGENCY_LABELS.soon, count: summary.by_urgency.soon, tone: "muted" },
  ];
}

/** conic-gradient stops for the ring; an empty range is one neutral circle. */
export function ringGradient(segments: RingSegment[]): string {
  const total = segments.reduce((sum, part) => sum + part.count, 0);
  if (!total) return "conic-gradient(var(--border) 0 100%)";
  let start = 0;
  const stops = segments.filter(part => part.count > 0).map(part => {
    const end = start + (part.count / total) * 100;
    const stop = `var(--ring-${part.tone}) ${start.toFixed(2)}% ${end.toFixed(2)}%`;
    start = end;
    return stop;
  });
  return `conic-gradient(${stops.join(", ")})`;
}

const messages: Record<string, string> = {
  VERSION_CONFLICT: "Ktoś zmienił tę sprawę w międzyczasie. Odświeżyliśmy listę — sprawdź stan i spróbuj ponownie.",
  STATE_UNCHANGED: "Sprawa ma już ten stan.",
  REASON_REQUIRED: "Podaj powód: obsłużenie lub zamknięcie bez zmiany terminu wymaga uzasadnienia.",
  CASE_OUTDATED: "Termin pojazdu już się zmienił. Ta sprawa dotyczy poprzedniej daty.",
  FORBIDDEN: "Nie masz uprawnień do zmiany stanu alertów.",
  NOT_FOUND: "Sprawa już nie istnieje. Odśwież listę.",
  VEHICLE_ARCHIVED: "Pojazd jest w archiwum. Przywróć go przed zmianą terminu.",
};

export function deadlineErrorMessage(code: string | undefined, fallback: string): string {
  return (code && messages[code]) || fallback;
}
