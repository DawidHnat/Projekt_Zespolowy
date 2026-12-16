# SCRUM-169 — Ochrona ręcznych zapisów kartoteki przy rollbacku po migracji 0011

## Problem (C15)
Podczas cofnięcia aplikacji do starszej wersji backendu (`dff6240`, sprzed `0011_vehicle_card`) działającej na rozszerzonym schemacie bazy, starszy `PATCH` kartoteki zapisuje `name`, `license_plate` lub `vehicle_type` (bez kolumny `card_version` i bez flag `manual_name`, `manual_license_plate`, `manual_vehicle_type`). Po wznowieniu synchronizacji WEBFLEET na nowszej aplikacji wartości mogły zostać nadpisane.

## Rozwiązanie
Migracja `0023_rollback_card_ownership` dodaje w PostgreSQL trigger `trg_vehicles_preserve_rollback_ownership` (`BEFORE UPDATE ON vehicles`) z jednoznacznym sygnałem transakcyjnym:
- Nowszy backend (`sync.py`, `fleet/router.py`) ustawia w transakcji `SET LOCAL fleet_flow.card_ownership_managed = 'true'`, więc trigger nie ingeruje ani w synchronizację WEBFLEET, ani w jawny reset flag `manual_* = FALSE`.
- Starszy backend (`dff6240`) nie ustawia tego parametru — dla każdej niezarządzanej aktualizacji zmieniającej `name`, `license_plate` lub `vehicle_type` (niezależnie od `card_version` i początkowej wartości `locally_edited`) trigger automatycznie ustawia `manual_* := TRUE` oraz `locally_edited := TRUE`.

## Procedura operatora przy rollbacku i powrocie
1. Przed przełączeniem obrazu sprawdzić, czy `alembic current` wskazuje `0030_merge_fuel_rollback` lub jej następcę. Rewizja łączy gałęzie `0029_merge_fuel_maintenance` i `0029_merge_rollback_ownership`. Potwierdzić kod HTTP 200 z `GET /api/health/ready`.
2. W czasie działania starszego backendu nie wykonywać stratnego `alembic downgrade`; odczyt i `PATCH` działają, a trigger automatycznie zabezpiecza własność zmienionych pól.
3. Po powrocie nowszego backendu zweryfikować `GET /api/health/ready`, uruchomić idempotentny cykl synchronizacji i zapisać w śladzie operatora: SHA obrazu, rewizję Alembic oraz wynik smoke.
