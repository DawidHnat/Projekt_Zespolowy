import { calendarDate } from "../../../shared/components/calendar-date.ts";

export type DocumentKind = "inspection" | "insurance";
type Limits = { max_file_bytes: number; max_files_per_kind: number };
type ItemState = { status: string; available: boolean };

// Extension and browser type must agree with SCRUM-58; the server checks the real content.
const extensions: Record<string, { mime: string; label: string }> = {
  pdf: { mime: "application/pdf", label: "PDF" },
  jpg: { mime: "image/jpeg", label: "JPG" },
  jpeg: { mime: "image/jpeg", label: "JPG" },
  png: { mime: "image/png", label: "PNG" },
};
export const documentAccept = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";
const MAX_NAME = 120;

export function formatFileSize(bytes: number): string {
  const format = (value: number) => value.toLocaleString("pl-PL", { maximumFractionDigits: 1 });
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${format(bytes / 1024)} KB`;
  return `${format(bytes / (1024 * 1024))} MB`;
}

export function documentTypeLabel(mime: string): string {
  return Object.values(extensions).find(item => item.mime === mime)?.label ?? "Plik";
}

/** Same characters on every system: macOS may supply decomposed Polish letters. */
export const uploadName = (name: string) => name.normalize("NFC").trim();

/** Message for the user, or an empty string when the file can be sent. */
export function documentFileError(file: { name: string; size: number; type: string }, limits: Limits): string {
  const name = uploadName(file.name);
  const dot = name.lastIndexOf(".");
  const expected = dot > 0 ? extensions[name.slice(dot + 1).toLowerCase()] : undefined;
  if (!expected || (file.type && file.type !== expected.mime && file.type !== "image/jpg"))
    return "Wybierz plik PDF, JPG lub PNG.";
  if (!file.size) return "Wybrany plik jest pusty.";
  if (file.size > limits.max_file_bytes)
    return `Plik przekracza limit ${formatFileSize(limits.max_file_bytes)}.`;
  if (name.length > MAX_NAME) return `Nazwa pliku może mieć najwyżej ${MAX_NAME} znaków.`;
  return "";
}

export function documentStatus(item: ItemState): string {
  if (item.available) return "Sprawdzony";
  if (item.status === "rejected") return "Odrzucony przez kontrolę bezpieczeństwa";
  if (item.status === "scanner_unavailable")
    return "Kontrola bezpieczeństwa niedostępna — pobieranie zablokowane";
  return "Oczekuje na kontrolę bezpieczeństwa";
}

/** Calendar days are compared as text, without a time zone. */
export function termState(date: string | null, today: string): "missing" | "overdue" | "valid" {
  if (!date || !calendarDate(date)) return "missing";
  return date < today ? "overdue" : "valid";
}

const messages: Record<string, string> = {
  FILE_TOO_LARGE: "Plik przekracza dozwolony rozmiar.",
  EMPTY_FILE: "Wybrany plik jest pusty.",
  INVALID_FILENAME: "Nazwa pliku zawiera niedozwolone znaki. Zmień ją i spróbuj ponownie.",
  INVALID_FILE_FORMAT: "Plik jest uszkodzony, ma zbyt wiele stron albo nie jest poprawnym PDF, JPG lub PNG.",
  UNSAFE_FILE_CONTENT: "Plik jest zaszyfrowany albo zawiera niedozwoloną zawartość.",
  IMAGE_DIMENSIONS_EXCEEDED: "Obraz ma zbyt duże wymiary.",
  DOCUMENT_LIMIT_REACHED: "Osiągnięto limit plików w tej sekcji.",
  MALWARE_REJECTED: "Plik został odrzucony przez kontrolę bezpieczeństwa.",
  SCANNER_UNAVAILABLE: "Kontrola bezpieczeństwa jest niedostępna. Plik nie został zapisany.",
  FILE_QUARANTINED: "Nowy plik nie przeszedł jeszcze kontroli bezpieczeństwa i nie został zapisany.",
  UPLOAD_STORAGE_UNCONFIGURED: "Magazyn plików nie jest skonfigurowany. Skontaktuj się z administratorem.",
  STORAGE_WRITE_FAILED: "Nie udało się zapisać pliku w magazynie. Spróbuj ponownie.",
  FILE_NOT_AVAILABLE: "Plik nie przeszedł jeszcze kontroli bezpieczeństwa.",
  NOT_FOUND: "Dokument już nie istnieje. Odśwież listę.",
  FORBIDDEN: "Nie masz uprawnień do zmiany dokumentów.",
  VERSION_CONFLICT: "Kartoteka zmieniła się podczas edycji. Wczytaj aktualne dane i sprawdź terminy.",
  VEHICLE_ARCHIVED: "Pojazd jest w archiwum. Przywróć go przed zmianą dokumentów.",
};

export function documentErrorMessage(code: string | undefined, fallback: string): string {
  return (code && messages[code]) || fallback;
}

/** A refused replacement keeps the stored document; without a known refusal the result is unknown. */
export function replacementErrorMessage(code: string | undefined): string {
  if (!code || !messages[code])
    return "Nie udało się potwierdzić zastąpienia pliku. Sprawdź listę i spróbuj ponownie.";
  return code === "NOT_FOUND" ? messages[code] : `${messages[code]} Poprzedni dokument został zachowany.`;
}
