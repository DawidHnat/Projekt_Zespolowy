# SCRUM-109 — Wykonanie zatwierdzonej retencji danych

## Zasada bezpieczeństwa (brak domyślnego usuwania)
Mechanizm `POST /api/v1/privacy/retention/run` (wyłącznie rola `admin`) nie przechowuje
sztywnych terminów retencji w kodzie. Każda kategoria danych bez jawnie zatwierdzonej
decyzji administratora danych (`SCRUM-113`, pole `retention_days`) jest automatycznie
pomijana (`skipped_no_policy`, `deleted: 0`).

## Tryb pracy
1. **Dry-run (`dry_run: true`)** — zwraca wyłącznie liczniki rekordów kwalifikujących się
   do usunięcia i pominiętych przez blokady (`legal_hold_vehicle_ids`, zachowanie
   adnotowanych przejazdów `preserve_annotated_trips`), bez treści GPS ani PII.
2. **Wykonanie partiami (`batch_size <= 500`)** — przerywalne i bezpieczne do ponowienia
   (idempotentne), z ustrukturyzowanym śladem audytowym `fleet_flow.privacy.retention`.

## Backup i odtworzenie (spójność z SCRUM-84 / SCRUM-87)
- Dane usunięte z aktywnej bazy znikają z kopii zapasowych dopiero po wygaśnięciu cyklu
  rotacji backupów określonego w polityce `SCRUM-84` / `SCRUM-113`.
- Po odtworzeniu starszej kopii zapasowej operator przed udostępnieniem aplikacji ponownie
  uruchamia zatwierdzoną wersję polityki retencji (`dry_run: true`, a następnie `dry_run: false`)
  oraz weryfikuje rejestr blokad prawnych, aby uniknąć przywrócenia danych po terminie retencji.
