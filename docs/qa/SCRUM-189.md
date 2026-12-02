# SCRUM-189 — backend serwisu olejowego

Zakres SCRUM-41: historia faktycznych wymian oleju i indywidualne interwały
10 000 km/365 dni. Czas to dni kalendarzowe Europe/Warsaw. Model odpowiada
kalkulatorowi SCRUM-80; serwer jest źródłem wyników i globalnej kolejności.
Filtry i sortowanie są wykonywane w SQL przed paginacją.

API `/api/v1/maintenance/oil` udostępnia listę oraz pod `/{vehicle_id}` stan,
`/history` historię, PUT `/interval` i POST `/changes`. Zapis wymaga sesji
admin/editor, Origin, wersji i UUID request_id. Viewer ma odczyt.
Ponowienie tego samego request_id i treści zwraca pierwotny wynik także po
zmianie wersji. Inne dane z tym ID dają 409; równoległy zapis innej operacji
ze starą wersją także daje 409. Blokada wiersza pojazdu obejmuje pierwszy zapis.
Jedna wymiana oleju na dzień: drugi niezależny wpis tego dnia zwraca 409.

Historia zawiera autora, rzeczywiste wykonanie i osobny czas wpisu. Dodanie
starszej wymiany nie zastępuje nowszej podstawy; porządek przebiegów podlega
walidacji. Brak lub stary pomiar nie jest zerem. Znana zaległość czasowa jest
nadal widoczna. Serwis nie aktualizuje Measurement ani nie odpytuje WEBFLEET.

Migracja `0017_oil_service` jest addytywna. Downgrade pustych tabel jest
odwracalny; gdy istnieją dane, zatrzymuje się przed usunięciem historii.
Rollback aplikacji może zachować nowy schemat. Usunięcie schematu z danymi
wymaga odrębnie sprawdzonej kopii/odtworzenia; nie omijać blokady.

Testy: `test_oil_service.py`, `test_oil_service_postgres.py`, kontrakt.
Sprawdzić 9999/10000/10001 km, 364/365/366 dni, późny wpis 111000 przy
aktualnym 112433 (1433 km od wymiany), starszy wpis, brak/stary odometr,
niezmienny pomiar źródła, retry/konflikt, role/obce źródło, globalną kolejność
przed stronami. Wymagane TEST_DATABASE_URL wskazuje izolowany localhost
fleet_flow_test*. Testy nie używają żywych integracji.

## Dostarczenie do main — 2.12.2026

PR #228 scalono do `fix/SCRUM-191-python313-image` jako `60429bd` już po
scaleniu #230 do `main`. Dlatego status Merged #228 nie oznaczał dostarczenia
API do main. Przyrost obejmuje oryginalne commity `38485ff` i `ac213ad`;
ich historia i autorstwo pozostają zachowane.

Gałąź `feat/SCRUM-189-oil-api-main` integruje ten sam zakres API z aktualnym
`main`. UI Serwisu (SCRUM-190) oraz karty paliwowe mają osobne przyrosty;
ten PR nie zamyka całego SCRUM-41. Po niezależnym review, zielonym CI i merge
API do main można przestawić bazę zależnych przyrostów na main. Odczyt
publicznej wersji, wdrożenie i smoke są dowodami dostarczenia po merge,
nie wynikiem samego przygotowania tej gałęzi.
