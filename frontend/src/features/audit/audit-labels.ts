import { withErrorReference } from "../../shared/api/error-reference";

export const ENTITY_LABELS: Record<string, string> = {
  vehicle: "Kartoteka pojazdu",
  vehicle_odometer: "Przebieg ręczny",
  vehicle_document: "Dokument / zdjęcie pojazdu",
  driver: "Kartoteka kierowcy",
  driver_assignment: "Przypisanie kierowcy",
  trip_annotation: "Adnotacja podróży",
  user_account: "Konto użytkownika",
  user_session: "Sesja i uwierzytelnianie",
  deadline_case: "Alert terminu (OC / badanie)",
  maintenance_entry: "Wpis serwisowy",
};

export const OPERATION_LABELS: Record<string, string> = {
  "vehicle.created": "Dodano pojazd ręczny",
  "vehicle.updated": "Zaktualizowano kartotekę pojazdu",
  "vehicle.archived": "Zarchiwizowano pojazd",
  "vehicle.restored": "Przywrócono pojazd z archiwum",
  "vehicle.source_linked": "Połączono pojazd ręczny z WEBFLEET",
  "vehicle.imported": "Zaimportowano dane z WEBFLEET",
  "vehicle.odometer_updated": "Zapisano ręczny odczyt przebiegu",
  "vehicle.document_dates_updated": "Zmieniono terminy badań / OC",
  "vehicle.document_uploaded": "Dodano skan dokumentu pojazdu",
  "vehicle.document_replaced": "Podmieniono skan dokumentu pojazdu",
  "vehicle.document_deleted": "Usunięto skan dokumentu pojazdu",
  "vehicle.photo_updated": "Zaktualizowano zdjęcie pojazdu",
  "vehicle.photo_deleted": "Usunięto zdjęcie pojazdu",
  "deadline_case.created": "Utworzono alert terminu",
  "deadline_case.state_changed": "Zmieniono stan alertu terminu",
  "deadline_case.resolved_by_date": "Alert rozwiązany zmianą terminu",
  "deadline_case.reopened_by_date": "Przywrócono alert po zmianie terminu",
  "driver.photo_updated": "Zaktualizowano zdjęcie kierowcy",
  "driver.photo_deleted": "Usunięto zdjęcie kierowcy",
  "maintenance.entry_created": "Dodano wpis serwisowy",
  "maintenance.entry_updated": "Poprawiono wpis serwisowy",
  "maintenance.entry_archived": "Przeniesiono wpis serwisowy do archiwum",
  "maintenance.entry_restored": "Przywrócono wpis serwisowy",
  "maintenance.attachment_added": "Dodano dokument do wpisu serwisowego",
  "maintenance.attachment_removed": "Usunięto dokument z wpisu serwisowego",
  "driver.created": "Dodano kierowcę",
  "driver.updated": "Zaktualizowano dane kierowcy",
  "driver_assignment.created": "Przypisano kierowcę do pojazdu",
  "driver_assignment.closed": "Zakończono przypisanie kierowcy",
  "trip_annotation.updated": "Zaktualizowano ewidencję przejazdu",
  "trip.manual_created": "Dodano ręczny wpis ewidencji",
  "trip.entry_updated": "Poprawiono wpis ewidencji",
  "trip.entry_excluded": "Wyłączono wpis z ewidencji",
  "trip.entry_restored": "Przywrócono wpis do ewidencji",
  "trip.entry_reordered": "Zmieniono kolejność wpisu w ewidencji",
  "auth.login_succeeded": "Zalogowano do aplikacji",
  "auth.login_failed": "Odrzucono próbę logowania",
  "auth.logout": "Wylogowano sesję",
  "auth.sessions_revoked": "Unieważniono wszystkie aktywne sesje",
  "auth.password_changed": "Zmieniono hasło konta",
  "auth.password_reset_confirmed": "Potwierdzono reset hasła",
  "auth.account_created": "Utworzono konto użytkownika",
  "auth.account_updated": "Zaktualizowano konto użytkownika",
  "auth.activation_sent": "Wysłano zaproszenie aktywacyjne",
  "auth.account_activated": "Aktywowano konto użytkownika",
  "auth.email_change_requested": "Zlecono zmianę adresu e-mail",
  "auth.email_changed": "Zmieniono adres e-mail konta",
};

export const FIELD_LABELS: Record<string, string> = {
  category: "Kategoria",
  performed_day: "Data wykonania",
  odometer_km: "Przebieg",
  workshop: "Warsztat",
  amount: "Kwota",
  currency: "Waluta",
  oil_change_id: "Wymiana oleju",
  attachment: "Dokument",
  origin: "Pochodzenie",
  name: "Nazwa",
  number: "Numer obiektu",
  license_plate: "Rejestracja",
  vehicle_type: "Typ pojazdu",
  make: "Marka",
  model: "Model",
  year: "Rok produkcji",
  vin: "VIN",
  fuel_type: "Paliwo",
  ownership_category: "Kategoria własności",
  leasing_company: "Leasingodawca",
  leasing_contract_no: "Nr umowy leasingu",
  leasing_end_on: "Koniec leasingu",
  leasing_buyout_on: "Wykup leasingu",
  first_registration_on: "Pierwsza rejestracja",
  first_registration_pl_on: "Pierwsza rejestracja w kraju",
  engine_capacity_cc: "Pojemność silnika (cm³)",
  power_kw: "Moc silnika (kW)",
  curb_weight_kg: "Masa własna (kg)",
  payload_kg: "Ładowność (kg)",
  axles: "Liczba osi",
  inspection_due_on: "Badanie techniczne",
  insurance_due_on: "Ważność OC",
  manual_odometer_km: "Przebieg ręczny (km)",
  manual_odometer_date: "Data odczytu przebiegu",
  gross_weight_kg: "DMC (kg)",
  passenger_seats: "Miejsca pasażerskie",
  vehicle_length_m: "Długość pojazdu (m)",
  tows_heavy_trailer: "Przyczepa ciężka (+E)",
  required_category_override: "Wymagana kat. (wyjątek)",
  archived: "W archiwum",
  archived_reason: "Powód archiwizacji",
  driver_id: "Kierowca (ID)",
  vehicle_id: "Pojazd (ID)",
  kind: "Rodzaj załącznika",
  mime_type: "Typ pliku",
  size_bytes: "Rozmiar (B)",
  scan_status: "Status skanera",
  version: "Wersja",
  due_on: "Termin",
  state: "Stan obsługi",
  reason: "Powód",
  resolution: "Rozstrzygnięcie",
  new_due_on: "Nowy termin",
  deleted: "Usunięto",
  display_name: "Nazwa wyświetlana",
  first_name: "Imię",
  last_name: "Nazwisko",
  identifier: "Identyfikator",
  active: "Aktywny",
  categories: "Kategorie prawa jazdy",
  photo_version: "Wersja zdjęcia",
  phone_configured: "Telefon skonfigurowany",
  email_configured: "E-mail skonfigurowany",
  started_at: "Początek przypisania",
  ended_at: "Koniec przypisania",
  purpose: "Cel przejazdu",
  description: "Opis przejazdu",
  start_label: "Początek trasy",
  end_label: "Koniec trasy",
  start_at: "Początek przejazdu",
  end_at: "Koniec przejazdu",
  excluded: "Wyłączony z ewidencji",
  excluded_reason: "Powód wyłączenia",
  position: "Pozycja w ewidencji",
  distance_km: "Dystans (km)",
  role: "Rola",
  status: "Status konta",
  needs_activation: "Wymaga aktywacji",
  username_changed: "Zmiana loginu",
  email_changed: "Zmiana adresu e-mail",
  profile_changed: "Zmiana danych profilu",
  activation_sent: "Wysłano aktywację",
  email_change_requested: "Żądanie zmiany e-mail",
  password_changed: "Zmiana hasła",
  password_reset: "Reset hasła",
  action: "Zdarzenie sesji",
  revoked_all: "Wylogowano wszystkie sesje",
};

export function formatAuditTimestamp(value: string): string {
  return new Intl.DateTimeFormat("pl-PL", {
    timeZone: "Europe/Warsaw",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

const VALUE_LABELS: Record<string, string> = {
  login_succeeded: "zalogowano",
  logout: "wylogowano",
  clean: "sprawdzony",
  manual: "wpis ręczny",
  webfleet: "WEBFLEET",
  open: "aktywny",
  todo: "do zrobienia",
  done: "wykonany",
  closed: "zamknięty",
  date_changed: "zmiana terminu",
  handled: "obsłużony bez zmiany terminu",
  quarantined: "w kwarantannie",
  rejected: "odrzucony",
  scanner_unavailable: "kontrola niedostępna",
  vehicle_photo: "zdjęcie pojazdu",
  inspection: "badanie techniczne",
  insurance: "ubezpieczenie OC",
};

export function formatAuditValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "brak";
  if (typeof value === "boolean") return value ? "tak" : "nie";
  if (Array.isArray(value)) return value.length ? value.map(formatAuditValue).join(", ") : "brak";
  if (typeof value === "string") {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      const [year, month, day] = value.split("-");
      return `${day}.${month}.${year}`;
    }
    return VALUE_LABELS[value] ?? value;
  }
  return String(value);
}

/** Readable message for a failed read; a server failure gets its support reference. */
export function auditReadError(text: string, error: unknown): string {
  return withErrorReference(text, error);
}

export function formatActorLabel(
  actorType: string,
  actor: { id: string; display_name: string } | null | undefined,
): string {
  if (actorType === "import") return "Import WEBFLEET";
  if (actorType === "system") return "System";
  return actor?.display_name || "Użytkownik";
}
