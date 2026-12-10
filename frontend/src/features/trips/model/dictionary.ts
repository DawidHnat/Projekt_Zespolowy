import { ApiError } from "../../../shared/api/client.ts";
import { withErrorReference } from "../../../shared/api/error-reference.ts";

export type DictionaryKind = "place" | "purpose";

export interface TripDictionaryEntry {
  id: string;
  kind: DictionaryKind;
  name: string;
  address: string | null;
  archived: boolean;
  archived_at: string | null;
  version: number;
  updated_at: string | null;
}

export function dictionaryValidation(name: string, address = ""): string | null {
  const cleanedName = name.trim();
  if (!cleanedName) return "Podaj nazwę wpisu.";
  if (cleanedName.length > 200) return "Nazwa może mieć maksymalnie 200 znaków.";
  if (/[\r\n]/.test(cleanedName)) return "Nazwa musi być jednowierszowa.";
  const cleanedAddress = address.trim();
  if (cleanedAddress.length > 500) return "Adres może mieć maksymalnie 500 znaków.";
  if (/[\r\n]/.test(cleanedAddress)) return "Adres musi być jednowierszowy.";
  return null;
}

export function filterActivePurposes(
  entries: TripDictionaryEntry[],
  query: string,
): TripDictionaryEntry[] {
  const term = query.trim().toLocaleLowerCase("pl-PL");
  return entries.filter(
    (entry) =>
      entry.kind === "purpose" &&
      !entry.archived &&
      (!term || entry.name.toLocaleLowerCase("pl-PL").includes(term)),
  );
}

export function dictionaryError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "DUPLICATE_ENTRY") {
      return "Wpis o takiej nazwie już istnieje w słowniku.";
    }
    if (error.code === "VERSION_CONFLICT") {
      return "Wpis został zmieniony przez inną osobę. Odśwież listę i spróbuj ponownie.";
    }
    if (error.status === 403) return "Brak uprawnień do edycji słownika.";
    if (error.status === 422) return "Sprawdź poprawność nazwy i adresu wpisu.";
  }
  return withErrorReference("Nie udało się zapisać wpisu słownika.", error);
}
