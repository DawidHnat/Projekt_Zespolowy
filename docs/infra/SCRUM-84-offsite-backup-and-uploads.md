# SCRUM-84 — Kopie cykliczne: baza + prywatny magazyn załączników poza VPS i ocena wariantu Scaleway

## Zakres spójnej kopii (`infra/backup/backup.py`)
1. **Baza + pliki w jednym snapshocie:** gdy ustawiono `FLEET_FLOW_UPLOADS_DIR`, skrypt pakuje prywatny katalog załączników (`uploads.tar.gz`, odrzucając symlinki) obok zrzutu PostgreSQL (`fleet-flow.dump`) oraz zapisuje w `manifest.json`:
   - `sha256` (zrzut bazy),
   - `uploads_sha256` (archiwum `uploads.tar.gz`),
   - `uploads_files` (posortowana mapa `ścieżka_względna -> sha256`).
2. **Spójna weryfikacja odtworzenia (`restore-check`):**
   - pobiera snapshot do katalogu tymczasowego, weryfikuje `sha256` bazy i `uploads.tar.gz`, bezpiecznie rozpakowuje pliki (blokada path traversal i symlinków) i potwierdza sumę kontrolną każdego pliku,
   - odtwarza bazę do jednorazowego kontenera PostgreSQL (`--network none`, `--tmpfs`),
   - sprawdza spójność powiązań: każdy `vehicle_attachments.storage_key` w odtworzonej bazie musi istnieć w odtworzonym archiwum `uploads` (`uploads_attachment_missing` przerywa test).
3. **Konfigurowalna retencja (zgodność z SCRUM-198 i końcem projektu 28.02.2027):**
   - `BACKUP_KEEP_DAILY` (domyślnie `7`), `BACKUP_KEEP_WEEKLY` (domyślnie `4`), `BACKUP_KEEP_MONTHLY` (domyślnie `6`).

## Analiza wariantu Scaleway Object Storage (bez aktywacji przed decyzją PO)
- **Proponowane cele odtworzenia (do decyzji PO):** RPO ≤ 24 h, RTO ≤ 24 h.
- **Szacowana objętość (MVP / projekt zaliczeniowy):** baza PostgreSQL ~50–200 MB + prywatne załączniki ~0,5–2 GB → łącznie < 5 GB (znacznie poniżej limitu promocyjnego 750 GB / 90 dni).
- **Ryzyko limitu transferu wychodzącego (75 GB / mies.):** codzienne pełne pobieranie kopii 2 GB w `restore-check` zużyłoby ~60 GB/mies. (blisko limitu 75 GB). Zalecenie: `backup` codziennie, pełny `restore-check` z pobraniem zewnętrznym co tydzień (lub z lokalnej weryfikacji sumy przed wysłaniem + cotygodniowy download-restore ~8–10 GB/mies.).
- **Płatność i zakończenie usługi:** Scaleway wymaga karty płatniczej (wyklucza wirtualne/prepaid); przed ewentualną aktywacją wymagana decyzja PO (Jakub Czaja), wyznaczenie opiekuna klucza i procedura usunięcia bucketu najpóźniej 28.02.2027 (zgodnie z `SCRUM-113` / `SCRUM-198`).
- **Status operacyjny:** usługa **nieaktywowana**, brak zmian na VPS.
