# SCRUM-212 — import raportów tras WEBFLEET XLSX

Rodzic [SCRUM-211](https://fleet-flow.atlassian.net/browse/SCRUM-211) obejmuje
również rzeczywisty import na wspólny serwer. Ten przyrost dostarcza kod,
syntetyczne testy i narzędzie operatora. Merge kodu nie oznacza odebranego
importu danych klienta ani ręcznego QA innej osoby.

## Dane i właściciel zapisu

Operator używa `python -m app.import_trip_files` w środowisku zatwierdzonego
backendu. Wymaga dostępu operatora do konsoli serwera oraz istniejącego
aktywnego edytora lub administratora; aktor jest sprawdzany ponownie pod
blokadą. Jest to zakres zapisu danych floty, zgodny z ręcznymi formularzami,
bez uprawnień zarządzania użytkownikami i bez zmiany roli konta.
Połączenie i źródło pochodzą ze standardowych ustawień
backendu. Nie wypisujemy adresu bazy, sekretów, nazw pojazdów ani komórek
arkusza w stdout. Prywatny plan powstaje jako nowy plik 0600.

Pliki klienta, mapowania rzeczywistych UUID i wyniki prywatnego podglądu nie
trafiają do Git, Jira ani artefaktów CI. Oryginały zachowuje uprawniony operator
poza repozytorium i publicznymi katalogami serwera. Narzędzie nie odczytuje
żywego WEBFLEET ani SMTP i nie uruchamia makr/formuł.

## Profil i walidacja

Obsługiwany jest jeden arkusz z 11 nagłówkami polskiego raportu: Pojazd, Dzień,
Czas rozpoczęcia/zakończenia, Czas jazdy [h], Drogomierz rozpoczęcia/zakończenia
[km], Odległość [km], Pozycja rozpoczęcia/zakończenia, Kierowca. Arkusze
pomocnicze są ignorowane; dwa pasujące arkusze są błędem. Limity: 20 plików,
5 MB na plik, 20 MB całej partii, 50 000 wierszy, 1000 elementów i 30 MB po
rozpakowaniu pojedynczego XLSX. Czytnik działa read-only z defusedxml.
Indeksy wierszy w XML są sprawdzane przed iteracją, także w arkuszach
pomocniczych: rosną ściśle i nie przekraczają 50 001 (nagłówek + limit danych).
Chroni to przed rozwijaniem ogromnych przerw między wierszami do pustych komórek.

Data pochodzi z wiersza, nie z nazwy pliku. Zapis dotyczy tylko dat rozpoczęcia
w roku 2026 w Europe/Warsaw. Pozycje innych lat są liczone jako pominięte.
Przejście północy zachowuje faktyczny koniec następnego dnia. Nieistniejąca
godzina DST jest błędem. Niejednoznaczność DST można rozstrzygnąć jedynie
unikalnym dopasowaniem podanego czasu jazdy; inaczej operator dostaje błąd
i partia nie jest zapisywana.

Brak dystansu pozostaje NULL. Dystans ujemny lub ponad 3000 km jest NULL
w obliczeniach i ma kod przyczyny; oryginalna liczba pozostaje w pochodzeniu
rekordu. Próg 3000 jest regułą podglądu tej partii, nie przelicznikiem trasy.
Nie podstawiamy zera, nie szacujemy drogi z licznika i nie geokodujemy adresów.
Nazwy kierowców z pliku nie tworzą osób ani przypisań. Jedyny możliwy kierowca
pochodzi z jednoznacznego, istniejącego historycznego przypisania.

## Podgląd, dopasowanie i zatwierdzenie

Przykłady używają wyłącznie umownych ścieżek i nazw kont:

```bash
python -m app.import_trip_files /private/reports/*.xlsx \
  --actor OPERATOR --mapping /private/mapping.json \
  --historical-labels /private/historical-labels.json \
  --preview-out /private/preview.json
```

Mapowanie to obiekt JSON etykieta źródłowa → UUID z bieżącego źródła. Nie
akceptujemy UUID innego źródła. Automatyczny wybór wymaga jednej dokładnej
nazwy/rejestracji/numeru lub jednego pełnego tokenu rejestracji. Nie stosujemy
końcówki tablicy ani wyboru pierwszego kandydata. Zmianę rejestracji rozstrzyga
operator według stabilnego oznaczenia źródła, zapisując jawne mapowanie.

`historical-labels.json` jest opcjonalną listą zatwierdzonych etykiet, dla
których rzeczywiście nie ma żadnego kandydata. Powstają wyłącznie archiwalne,
nieaktywne pojazdy ręczne, bez GPS i bez zgadywania rejestracji. Decyzja o ich
utworzeniu musi pochodzić od PO/operatora. Utworzenie ma zdarzenie audytu.

Po sprawdzeniu planu:

```bash
python -m app.import_trip_files /private/reports/*.xlsx \
  --actor OPERATOR --mapping /private/mapping.json \
  --historical-labels /private/historical-labels.json \
  --commit --expected-plan-sha256 HASH_Z_PODGLADU
```

Zmiana planu, błędy lub nierozpoznane pojazdy blokują całą transakcję.
`--keep-existing` jest osobną, jawną decyzją zachowania konfliktowych danych
istniejącej historii; nie zmienia tych danych. Flaga musi występować już
w podglądzie, a operator rozlicza licznik `kept_existing`.

Zapis używa tej samej blokady źródła co importer historii API. Dokładne
ponowienie partii zwraca istniejące potwierdzenie. Nakładające raporty są
porównywane po UUID pojazdu i przedziale UTC; zmienione fakty oznaczają konflikt,
a nie nowy przejazd. Plik nie ma tripid: dwa nierozstrzygalne rekordy tego
samego przedziału są blokowane, nie arbitralnie scalane.

## Historia i współpraca z API

`trip_file_imports` jest potwierdzeniem partii (aktor, czas, SHA-256, liczniki),
a `trip_file_entries` zachowuje źródłowy dystans/liczniki, problemy i powiązanie
z niezmiennym UUID przejazdu. Cele/opisy i kierowcy adnotacji nie są zmieniane.
Usunięcie przejazdu przez uprawnioną retencję usuwa jego pochodzenie kaskadowo.

Przejazd plikowy ma zarezerwowany identyfikator `xlsx:`. Nie jest wycofywany
dlatego, że nie znalazł się w jednym raporcie API. Gdy API dostarczy dokładnie
pasujący przedział pojazdu, przejmuje ten sam UUID i nadaje własny tripid,
zachowując lokalne adnotacje. Dalej obowiązują zwykłe reguły aktualizacji API.
Brak dokładnego dopasowania nie uprawnia do zgadywania, który wpis połączyć.

GET `/api/v1/trips/file-imports` wymaga sesji i jest ograniczony do bieżącego
źródła. Zwraca potwierdzenia, liczbę zapisanych przejazdów i dostępne pojazdy,
w tym historyczne. Nie zwraca surowych arkuszy ani nazwisk z pliku. Ewidencja
otwiera ostatni rzeczywisty miesiąc po wybraniu akcji, a brudny formularz
blokuje zmianę. Pokrycie XLSX jest jawnie częściowe: plik nie potwierdza pełnego
raportu dnia, postojów ani geometrii GPS.

## Migracja, backup i powrót

Migracja `0023_trip_file_imports` rozszerza `0022_merge_trip_dict_oil_email`
o dwie tabele; nie modyfikuje zapisanych Trip/TripAnnotation. Przed importem
operator zachowuje chroniony dump bazy, pełny SHA aplikacji oraz manifest
SHA-256 plików. Próba upgrade/downgrade/upgrade i dump/restore odbywa się na
wydzielonym PostgreSQL z danymi syntetycznymi. Wynik i liczby zapisujemy w PR.

W razie błędu zapis jest wycofywany w całości. Po zatwierdzeniu nie usuwamy
partii w ciemno: użytkownicy mogli dopisać adnotacje. Powrót do kodu sprzed
tej migracji nie może obejmować odświeżania historii przez stary importer,
który nie rozumie `xlsx:`. Najpierw wstrzymać takie operacje lub zastosować
uzgodnione odtworzenie bazy. Downgrade zachowuje przejazdy i adnotacje, lecz
usuwa metadane importu; nie jest zwykłą operacją cofania wczytanej partii.

Rodzic211 wymaga dopiero późniejszego, rzeczywistego importu na serwerze,
sprawdzenia API/UI, liczby rekordów i idempotentnego ponowienia. Żaden wynik
testów syntetycznych nie oznacza wykonania tego kroku.

## Zakres bezpieczeństwa przyrostu

| ASVS v5.0.0 | Kontrola w tym przyroście i dowód |
| --- | --- |
| 8.1.1, 8.2.1, 8.3.1 | Konsola operatora: admin/editor zapisują, viewer i konto nieaktywne otrzymują odmowę. Rola jest ponownie odczytywana pod blokadą. `test_operator_roles_match_fleet_write_permissions`, `test_operator_permission_is_refetched_under_lock`. Nie dodajemy zapisu HTTP. |
| 8.2.2 | Mapowanie nie przyjmuje pojazdu spoza źródła; odczyt potwierdzeń jest izolowany po źródle. `test_changed_plan_source_isolation_and_admin_permission`, `test_import_receipts_and_partial_coverage_are_scoped_and_have_no_raw_cells`. |
| 2.2.1, 2.2.2 | Limity plików/wierszy/ZIP, odrzucanie formuł i encji XML, jawne błędy typów/DST. `test_xml_entities_and_file_limits_are_rejected_without_cell_contents` oraz testy parsera. |
| 14.1.1, 14.1.2, 14.2.4 | Dane tras obejmują czasy, adresy i dostępne dystanse; nowe pochodzenie przechowuje liczniki, dystans źródła i kody problemów, bez nazwisk z arkusza. Potwierdzenie partii zawiera aktora, skrót i agregaty. Dostęp sesyjny jak do istniejącej historii; źródła i mapowania pozostają w prywatnym katalogu operatora. Testy obejmują brak surowych komórek w API, wycofanie transakcji, retencję pochodzenia i restore. Otwarte uzgodnienia całej klasyfikacji/retencji z SCRUM-198 nie są zamykane przez ten PR. |

To zakres kontroli zmienianego kodu, nie deklaracja zgodności całego ASVS L2.
Aktualny wynik i SHA są w PR; niezależny reviewer potwierdza ocenę przed merge.

## Weryfikacja autora — 11.12.2026

Środowisko lokalne: macOS, Python 3.13, Node 22, wydzielony PostgreSQL 17,
Chromium Playwright. Wykonanie przez agenta na polecenie Jakuba; nie jest to
niezależny odbiór Dawida ani Marcela. SHA końcowej wersji wskazuje PR.

- `ruff check .` i `ruff format --check .`: PASS.
- Pełny `pytest` z `TEST_DATABASE_URL`: 586 PASS, 2 pominięcia istniejących
  przypadków, 0 FAIL. Obejmuje migracje upgrade/downgrade/upgrade,
  role operatora, blokadę PostgreSQL i przejęcie przejazdu przez atrapę API
  z zachowaniem UUID oraz ręcznej adnotacji.
- `npm test`: 106 PASS. `npm run build`, kontrola generowanych kontraktów
  i linków Markdown: PASS.
- Playwright: nowy scenariusz importu desktop/mobile 2/2 PASS; istniejąca
  regresja ewidencji desktop/mobile 14/14 PASS. Nowy scenariusz sprawdza
  rzeczywisty zapis do syntetycznej bazy, wybór okresu, zapis celu, blokadę
  brudnego formularza, axe i brak poziomego przewijania. Obejrzano oba zrzuty.
- Autorska próba `pg_dump`/`pg_restore` bazy E2E: odtworzono 3 przejazdy,
  2 wpisy pochodzenia, 1 potwierdzenie partii i 1 ręczną adnotację; treść celu
  zachowana. W odtworzonej bazie usunięcie nieopisanego przejazdu usuwało tylko
  jego pochodzenie, zachowując potwierdzenie. Downgrade do 0022 i powrót do
  head zachowały pozostałe przejazdy i adnotację. Downgrade usuwa pochodzenie,
  zgodnie z ograniczeniem opisanym wyżej. Właściciel infrastruktury powinien
  potwierdzić procedurę przed wdrożeniem, zgodnie z Definition of Done.

Wymagane CI, niezależne review i import/odbiór na serwerze pozostają osobnymi
dowodami. Nie zastępuje ich żaden z powyższych wyników lokalnych.

## Poprawki po przeglądzie — 11.12.2026

Podgląd rozpoznaje także nakładające się przedziały z różnymi granicami,
w tym rekord zaczynający się przed początkiem importowanego okna. Kod
`AMBIGUOUS_TRIP_OVERLAP` blokuje całą transakcję; `--keep-existing` nie jest
zgodą na utworzenie drugiego niejednoznacznego przejazdu. Dotyczy to istniejącej
historii oraz wierszy z nakładających się plików. Stykające się końce kolejnych
przejazdów pozostają prawidłowe. Indeks przedziałów używa posortowanych czasów
startu i maksymalnych końców, zamiast pełnego skanowania historii dla każdego
wiersza. Dokładne powtórzenie zachowuje dotychczasową idempotencję.

Późniejszy odczyt API również odmawia zapisu przy niejednoznacznym pokryciu
wpisu XLSX (`AMBIGUOUS_FILE_HISTORY`). Nie dopisuje duplikatu ani nie zmienia
ręcznej adnotacji. Bezpośrednie dopasowanie nadal przejmuje ten sam UUID.
Regresje PostgreSQL sprawdzają oba kierunki oraz istniejący niejednoznaczny
stan historyczny. Rozstrzygnięcie niejednoznacznych źródeł należy do operatora;
program nie wybiera arbitralnie jednego wpisu.

PR #305 jest teraz zależny od #282. Migracja
`0025_merge_trip_file_fuel_photos` łączy `0023_trip_file_imports` z
`0024_merge_fuel_driver_photos`, zachowując obie ścieżki upgrade. Kontrakty
wygenerowano po połączeniu definicji obu modułów; zależności zachowują
cryptography, openpyxl i defusedxml. Kolejność: review/merge #282, następnie
przestawienie bazy #305 na main, ponowna kontrola aktualnej wersji i review/merge
#305. Sam merge #282 nie obejmuje importera tras.

Końcowa lokalna regresja połączonej wersji: Ruff check/format PASS,
pytest PostgreSQL 620 PASS / 2 istniejące SKIP, npm test 111 PASS i build PASS.
Playwright dla importu, kart, serwisu, kierowców i ręcznych pojazdów: 78/78 PASS,
profile desktop/mobile. Kontrakty generowane i linki Markdown PASS.
Dodatkowa próba dump/restore wspólnej bazy zachowała 3 przejazdy, 2 pochodzenia,
1 potwierdzenie importu, 1 ręczny cel oraz 2 karty paliwowe. `alembic check`
na odtworzonej bazie PASS. Dane wyłącznie syntetyczne. Jest to autorski wynik
agenta na polecenie Jakuba, nie niezależne zatwierdzenie właściciela infrastruktury.
