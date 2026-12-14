import { ApiError } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
export function fuelError(error: unknown, fallback: string) {
  const messages: Record<string, string> = {
    CARD_IDENTIFIER_TAKEN:
      "Wewnętrzny identyfikator karty jest już używany. Nazwa i ostatnie cztery cyfry mogą się powtarzać.",
    CARD_VEHICLE_UNAVAILABLE:
      "Pojazd jest niedostępny. Wybierz dostępny pojazd lub odepnij kartę.",
    CARD_VERSION_CONFLICT:
      "Inna osoba zmieniła kartę. Odczytaj aktualny stan, sprawdź różnice i ponów zapis. Szkic zachowano.",
    CARD_PIN_OPERATOR_CONFLICT:
      "Przed zmianą operatora administrator musi usunąć zapisany PIN.",
    CARD_PIN_FORMAT:
      "Sprawdź format PIN. MOL i ORLEN: dokładnie cztery cyfry; inne sieci: od 1 do 16 cyfr.",
    PIN_UNAVAILABLE:
      "Bezpieczny magazyn PIN jest niedostępny lub wymaga konfiguracji przez operatora aplikacji.",
    CARD_PIN_MISSING: "Ta karta nie ma zapisanego PIN-u.",
    FORBIDDEN: "Nie masz uprawnień do tej operacji.",
  };
  return error instanceof ApiError && messages[error.code]
    ? messages[error.code]
    : withErrorReference(fallback, error);
}
export const fuelDay = (value: string | null) =>
  value
    ? new Intl.DateTimeFormat("pl-PL", {
        dateStyle: "medium",
        timeZone: "UTC",
      }).format(new Date(`${value}T12:00:00Z`))
    : "Brak daty ważności";
export const fuelTime = (value: string) =>
  new Intl.DateTimeFormat("pl-PL", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Warsaw",
  }).format(new Date(value));
