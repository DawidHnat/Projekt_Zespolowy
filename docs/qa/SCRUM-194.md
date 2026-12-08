# SCRUM-194 — konfiguracja i odtworzenie klucza PIN

## Stan na 03.12.2026

**Aktywacja development: BLOCKED.** VPS i `main` mają SHA
`a1c396f21d3cabcfc255d044412b16311c9d2d77` bez modułu `fuel_cards`.
Nie wygenerowano klucza operacyjnego, nie zmieniano konfiguracji serwera
i nie uruchamiano deploymentu. Wykonano odczyt przez istniejące konto
administratora `ubuntu`, ze sprawdzeniem zapisanego klucza hosta SSH.
Plik `/opt/fleet-flow/shared/fuel-pin.raw.env` nie istnieje.
HTTPS `/api/health/ready` zwróciło 200 i `status=ok` bez wyłączania TLS.

PR [#233](https://github.com/DawidHnat/Projekt_Zespolowy/pull/233) scalono do
gałęzi API kart, [#232](https://github.com/DawidHnat/Projekt_Zespolowy/pull/232)
do gałęzi podglądu kart. Późniejsze scalenia do gałęzi Serwisu nie dostarczyły
całego przyrostu do `main`. Końcowa gałąź Serwisu z kartami i poprawką #235 ma
SHA `5db8dbb2464db43c83a93ab2a3b051497b40b29f`; użyto jej wyłącznie w lokalnej
próbie odtworzenia. Status Merged do gałęzi zależności nie spełnia warunku
aktywacji z SCRUM-194.

Warunek wznowienia: niezależny przegląd i dostarczenie pełnego zakresu
[SCRUM-192](https://fleet-flow.atlassian.net/browse/SCRUM-192) oraz
[SCRUM-193](https://fleet-flow.atlassian.net/browse/SCRUM-193) do `main`,
scalenie narzędzi tego zadania, zielone CI i standardowe wdrożenie tej wersji.
Nie stosujemy ręcznego wdrożenia gałęzi ani obchodzenia review.

## Odpowiedzialność i granice

Właściciel zadania, kopii klucza i rotacji: **Jakub Czaja**.
Opiekun infrastruktury i niezależny reviewer: **Dawid Hnat**.
Przekazanie opieki nad kluczem wymaga rzeczywistego potwierdzenia dostępu
do kopii; samo zatwierdzenie kodu nie jest takim przekazaniem.

Klucz jest niezależny od hasła bazy, SMTP, sesji i hasła restic.
Umożliwia odczyt PIN; nie przechowujemy go w Jira/PR/logach, obrazie,
`DEV_RUNTIME_ENV`, artefaktach ani katalogu `shared/backups`.
`fuel-pin.raw.env` trafia wyłącznie do API. Compose odczytuje literalne JSON
przez `format: raw`, po innych plikach env. Brak pliku nie blokuje zwykłego
rejestru i nie wytwarza klucza domyślnego.

Kopia operacyjna musi być **poza VPS i poza repozytorium backupów bazy**,
w zatwierdzonym szyfrowanym magazynie pod kontrolą właściciela, dostępnym
także po utracie VPS. Plik 0600 w prywatnym katalogu jest warunkiem lokalnym;
sam nie dowodzi szyfrowania dysku ani niezależności hosta. Zapisz identyfikator
magazynu, właściciela i wynik odzyskania, bez wartości klucza. Dopóki magazyn
nie został wybrany i rzeczywista kopia nie została odebrana, aktywacja jest BLOCKED.

Do przyszłej kopii przygotowano prywatny katalog `pin-recovery` w lokalnym
Application Support Fleet-Flow na Macu Jakuba, poza Git i poza VPS.
Sprawdzono rzeczywiste `FileVault is On`, właściciela oraz prawa 0700.
Katalog nie zawiera klucza operacyjnego. To gotowość miejsca kopii;
rzeczywisty transfer i odzyskanie klucza po wdrożeniu pozostają do wykonania.

## Narzędzie operatora

[`pin_keys.py`](../../infra/deploy/pin_keys.py) używa standardowej biblioteki
Pythona. Jawne `generate` tworzy 32 losowe bajty i zapis Fernet w URL-safe base64.
Nie uruchamia bazy, SMTP, synchronizacji ani deploymentu.
Każdy docelowy katalog musi już istnieć, należeć do wykonawcy i mieć 0700;
pliki mają 0600. Wymagane są ścieżki bezwzględne bez dowiązań.
Odrzucane są checkouty Git, katalogi dumpów, symlinki, hardlinki, błędna lista,
duplikaty kluczy i próba nadpisania pliku. Zapis publikuje dopiero kompletny,
zsynchronizowany plik. Wygenerowanie kolejnej wersji nigdy nie podmienia aktywnej.

```bash
python3 pin_keys.py generate --output /PRYWATNY_KATALOG/pin.staged
python3 pin_keys.py copy --source /PRYWATNY_KATALOG/pin.staged --output /INNY_PRYWATNY_KATALOG/pin.copy
python3 pin_keys.py verify --source /PRYWATNY_KATALOG/pin.staged --backup /INNY_PRYWATNY_KATALOG/pin.copy
```

`copy` może służyć również do odtworzenia z kopii. Narzędzie wypisuje tylko
wynik, liczbę kluczy i identyfikator SHA-256 losowego keyringu, nigdy klucz lub PIN.
Weryfikacja dwóch plików na tej samej maszynie nie jest odbiorem kopii poza VPS.

## Aktywacja po spełnieniu zależności

1. Właściciel potwierdza w GitHub aktualne niezależne review, CI i obecność
   całego przyrostu kart w `main`. Standardowy pipeline musi wdrożyć zatwierdzony
   SHA. Zapisz SHA, run CI/deploy, datę, wykonawcę i okno zmiany.
2. Przed tworzeniem klucza sprawdź wersję na VPS, prawidłowe HTTPS/readiness
   i właściwy kod w kontenerze API. Uruchom jako administrator:

   ```bash
   sudo python3 /opt/fleet-flow/current/infra/deploy/pin_keys.py preflight \
     --release-dir /opt/fleet-flow/current --approved-sha ZATWIERDZONY_PELNY_SHA
   ```

   `preflight` wymaga zgodnego manifestu SHA, modułu kart i osobnego pliku
   Compose. Nie zastępuje sprawdzenia review/CI, HTTPS ani zawartości obrazu.
   FAIL zatrzymuje aktywację. Nie twórz pustych plików, by obejść kontrolę.
3. Na VPS utwórz prywatny katalog staging `root:root 0700` poza checkoutem,
   dumpami i artefaktami, np. `/opt/fleet-flow/shared/pin-key-stage`.
   Wywołaj `generate --output .../pin.staged` jako root. Nie używaj `echo`,
   debugowania powłoki ani klucza wpisanego w polecenie.
4. Przekaż ten plik przez SSH z weryfikacją hosta bezpośrednio do prywatnego
   pliku tymczasowego na maszynie właściciela, z `umask 077`, lub do uzgodnionego
   magazynu sekretów. Przekierowanie musi kończyć się w pliku, nie w terminalu
   lub logu. Nie pobieraj ani nie przekazuj przy tym dumpu bazy.
   Użyj `copy` do zapisania trwałej, odrębnej kopii i `verify` do jej odczytu.
   Porównaj identyfikator keyringu z plikiem staging przez bezpieczny kanał.
   Potwierdź szyfrowanie magazynu oraz możliwość odzyskania po utracie VPS.
5. Dopiero po odbiorze kopii zapisz aktywny plik
   `/opt/fleet-flow/shared/fuel-pin.raw.env` jako `root:root 0600`, w katalogu
   `root:root 0700`. Do pierwszej instalacji użyj `copy` — istniejący plik
   spowoduje FAIL i wymaga wyjaśnienia, nigdy ponownego generowania w ciemno.
   W pliku jest jedna linia `FUEL_CARD_PIN_KEYS=` i lista JSON, bez dodatkowych
   cudzysłowów wokół całej listy. Nie kopiuj wartości z terminala.
6. Ponów standardowe wdrożenie **bieżącego** zatwierdzonego SHA `main`, aby
   odtworzyć API z nowym env_file. Nie cofaj wydania ani nie restartuj bazy.
   Sprawdź metadane pliku, obecność konfiguracji wewnątrz API jako boolean,
   HTTPS/readiness i SHA. Nie wypisuj `docker inspect`, `env` ani rozwiniętego
   `docker compose config` — mogą zawierać wszystkie sekrety aplikacji.
7. W kontrolowanej próbie na danych syntetycznych potwierdź: zapis/odczyt
   tylko admin, 403 editor/viewer, Origin, `no-store`, audyt bez PIN/klucza,
   brak PIN w zwykłych odpowiedziach oraz ponowienie zapisu z tym samym request_id.
   Próba bazy po odtworzeniu musi używać osobnego kontenera/bazy testowej.
   Nie odtwarzaj dumpu na działającą bazę i nie używaj kart klientów.
8. Zapisz rezultat, SHA, środowisko, opiekuna i dowody bez sekretów. Usuń
   zbędny staging dopiero po potwierdzeniu aktywnego pliku i odrębnej kopii.
   Nie kasuj punktu odzyskiwania. Odbiór operacyjny zadania wymaga wszystkich
   tych kroków; samo scalenie narzędzi go nie zastępuje.

## Rotacja i powrót

Przed rotacją potwierdź ważną kopię bazy i odpowiadający jej odrębny keyring.
Wygeneruj **nowy plik** przez `generate --previous AKTYWNY --output NOWY_STAGE`:
nowy klucz będzie pierwszy, wszystkie stare zostaną zachowane. Utrwal
nową kopię poza VPS, zweryfikuj odzyskanie i dopiero potem atomowo podmień
aktywny plik z prawami 0600 oraz odtwórz API przez bieżący pipeline.
Zachowaj poprzedni plik jako kontrolowany punkt powrotu poza dumpami.

Sprawdź odczyt starego ciphertext, nowy zapis i retry starego request_id.
MultiFernet używa pierwszego klucza do nowych zapisów, pozostałych do odczytu.
Ten przyrost **nie usuwa starych kluczy ani nie przepisuje bazy**.

Szczególnie istotne: stare klucze chronią także MAC historycznych ponowień
`CardMutation`, nie tylko ciphertext. Samo ponowne zaszyfrowanie PIN-ów nie
upoważnia do usunięcia klucza: utracisz weryfikację starych retry i odczyt
starszych backupów. Usunięcie wymaga osobnego uzgodnionego planu retencji
request_id, migracji danych i odbioru odtwarzalności wszystkich zachowywanych
kopii. Limit czterech kluczy jest twardy; narzędzie odmawia piątego i niczego
nie nadpisuje. Wycofanie klucza nie jest częścią automatycznej rotacji.

Przed pierwszym zapisem nowym kluczem można wrócić do sprawdzonego starego
pliku. Po przyjęciu nowych zapisów powrót musi **zachować nowy klucz**;
odrzucenie go spowoduje utratę odczytu tych PIN-ów. Nie cofamy schematu ani
nie kasujemy historii kart. W razie utraty magazynu klucza rejestr pozostaje
czynny, operacje PIN zgłaszają niedostępność. Najpierw odtwórz właściwy keyring
z kopii; nie zastępuj go nowym losowym kluczem.

## Powtarzalna próba odtworzenia

[`check_pin_recovery.py`](../../infra/deploy/check_pin_recovery.py) wymaga
sprawdzonego backendu z SCRUM-192, jego zależności i klientów PostgreSQL.
W katalogu `backend` takiej wersji, z czystym środowiskiem i lokalnym,
izolowanym PostgreSQL uruchom:

```bash
PYTHONPATH=. python /SCIEZKA/DO/infra/deploy/check_pin_recovery.py \
  --host 127.0.0.1 --port PORT_TESTOWY --user UZYTKOWNIK_TESTOWY \
  --pg-bin-dir /KATALOG/KLIENTOW_POSTGRESQL
```

Nie ustawiaj produkcyjnego `DATABASE_URL`, WEBFLEET, SMTP lub PGSERVICE.
Narzędzie przyjmuje wyłącznie adres loopback, samo tworzy dwie losowo nazwane
bazy `fleet_flow_test_pin_*` i usuwa **wyłącznie te utworzone bazy** w finally.
Wymaga uprawnienia CREATE DATABASE w izolowanej instancji testowej.
Wykonuje prawdziwe migracje, sesje/API, `pg_dump -Fc`, `pg_restore`, utratę
aktywnego pliku klucza i odtworzenie z oddzielnej kopii. PIN-y, hasła i klucze
są generowane wyłącznie do tej próby; dump i klucze leżą w oddzielnych
prywatnych katalogach tymczasowych i są sprzątane. Błędy i stdout nie zawierają
odpowiedzi API, wyjątków sterownika ani sekretów.

## Dowody lokalne

Wykonanie: Codex na polecenie Jakuba Czai, 03.12.2026. macOS, Python 3.13,
PostgreSQL 17 na `127.0.0.1:55804`, klienci pg_dump/pg_restore 18.3,
cryptography 51.0.0, Docker Compose 5.7.1. Dodatkowa piaskownica blokowała
sieć poza własną bazą i odczyt katalogu domowego. Klucze operacyjne nie były używane.

| Kontrola | Oczekiwany wynik | Rzeczywisty wynik |
| --- | --- | --- |
| Pełny pytest przyrostu na bazie main | Brak regresji, także PostgreSQL i migracje | PASS: 438, 1 istniejący opt-in SKIP backupu restic/Docker |
| Testy plików klucza | Prawa/ścieżki/format/rotacja/odtworzenie/brak nadpisania/wyścig | PASS: 23 testy wliczone wyżej, także niekompletny zapis i niezgodne z Compose przełamania linii |
| Ruff backend + narzędzia | Check i format bez naruszeń | PASS |
| Rzeczywisty Compose config, dane syntetyczne | Literalna lista JSON tylko w API, brak pliku opcjonalny | PASS; rozwiniętego configu nie publikowano |
| Migracje → PIN → pg_dump → pg_restore → oddzielny klucz | PIN odczytywalny po utracie aktywnego pliku | PASS na backendzie `5db8dbb`; [11 scenariuszy](SCRUM-194-recovery.json) |
| Admin, editor/viewer, Origin, izolacja źródła, no-store, audyt | Uprawnienia i brak sekretów poza ujawnieniem admin | PASS w izolowanej próbie |
| Zły klucz, restart, stary retry, nowy primary | Fail closed / poprawny retry i nowy zapis | PASS w izolowanej próbie |
| HTTPS development i readiness | TLS poprawny, status 200 | PASS, odczyt bez logowania |
| Prywatne miejsce kopii poza VPS | Szyfrowany dysk właściciela, katalog 0700 poza Git | PASS: FileVault On i metadane; bez klucza operacyjnego |
| Dostarczenie modułu i konfiguracja klucza na VPS | Zatwierdzony przyrost na main i odebrana niezależna kopia | BLOCKED: moduł nie jest na main/VPS, magazyn kopii nie został odebrany |

To dowód lokalnej procedury, nie operacyjnego odzyskania po utracie VPS.
Dokładny SHA narzędzi, CI i stan odbioru zapisuje PR/Jira. Narzędzia mają
osobne podzadanie [SCRUM-197](https://fleet-flow.atlassian.net/browse/SCRUM-197).
Jego merge kończy wyłącznie podzadanie. SCRUM-194 pozostaje otwarte, zanim
aktywacja i niezależna kopia nie zostaną faktycznie odebrane.
Nie dodano sprintu, terminu, płatnego storage ani automerge.

Źródła: [Fernet/MultiFernet](https://cryptography.io/en/latest/fernet/),
[env_file / raw w Compose](https://docs.docker.com/reference/compose-file/services/#env_file).
