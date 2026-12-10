# SCRUM-169 — Ochrona ręcznych zapisów kartoteki przy rollbacku po migracji 0011

## Problem (C15)
Podczas cofnięcia aplikacji do starszej wersji backendu (sprzed `0011_vehicle_card`) działającej na rozszerzonym schemacie bazy, starszy `PATCH` kartoteki zapisuje `name`, `license_plate` lub `vehicle_type` i zwiększa `vehicles.card_version`, ale nie ustawia flag własności `manual_name`, `manual_license_plate`, `manual_vehicle_type`. Po ponownym uruchomieniu nowszej aplikacji i wznowieniu synchronizacji WEBFLEET wartości mogły zostać nadpisane.

## Rozwiązanie
Migracja `0023_rollback_card_ownership` dodaje w PostgreSQL trigger `trg_vehicles_preserve_rollback_ownership` (`BEFORE UPDATE ON vehicles`):
- gdy `NEW.card_version > OLD.card_version` (wyłącznie ręczny zapis kartoteki zwiększa `version`; `sync.py` nie inkrementuje `version`),
- dla każdego z pól `name`, `license_plate`, `vehicle_type`, jeśli wartość uległa zmianie (`IS DISTINCT FROM`) bez jawnej zmiany odpowiadającej flagi `manual_*`, trigger automatycznie ustawia `manual_* := TRUE`.
- jawny reset pola przez nowszy backend (`NEW.manual_* IS DISTINCT FROM OLD.manual_*`) pozostaje w pełni respektowany.

## Procedura operatora przy rollbacku i powrocie
1. Przed przełączeniem obrazu potwierdzić rewizję bazy (`alembic current` ≥ `0023_rollback_card_ownership`) oraz `GET /api/health/ready` (`200`).
2. W czasie działania starszego backendu nie wykonywać stratnego `alembic downgrade`; odczyt i `PATCH` działają, a trigger automatycznie zabezpiecza własność zmienionych pól.
3. Po powrocie nowszego backendu zweryfikować `GET /api/health/ready`, uruchomić idempotentny cykl synchronizacji i zapisać w śladzie operatora: SHA obrazu, rewizję Alembic oraz wynik smoke.
