# SCRUM-214 — ClamAV i prywatny volume (przyrost SCRUM-202)

11.12.2026 właściciel zatwierdził w rozmowie uruchomienie lokalnego ClamAV i trwałego prywatnego magazynu na VPS. Usługa używa istniejącego VPS; nie aktywuje zewnętrznego płatnego API. Wdrożenie przez PR/review i dotychczasowe CI/CD.

## Konfiguracja

- API otrzymuje FLEET_FLOW_UPLOAD_DIR=/var/lib/fleet-flow/uploads. Named volume uploads zachowuje clean i quarantine pomiędzy wdrożeniami. Jednorazowy uploads-init ustawia właściciela 10001:10001 i tryb 0700, bez sieci ani dostępu do sekretów. CHOWN i FOWNER umożliwiają ponowienie inicjalizacji także po zmianie właściciela wolumenu. Pliki 0600 i autoryzacja pozostają w istniejącym PrivateAttachmentStore.
- Oficjalny obraz clamav/clamav przypięto do odczytanego digestu sha256:cc5dfc094ba3afcec914ce00a860e9263d24ac6625131fc69c943cdd2bae5f56. Baza sygnatur jest trwała w clamav_data, FreshClam aktualizuje ją standardowo.
- ClamD nie ma publicznego portu, montowania magazynu aplikacji ani danych bazy. API przesyła zawartość przez INSTREAM w wewnętrznej sieci Dockera. Tylko dokładna odpowiedź stream: OK z terminatorem NUL pozwala publikować. FOUND odrzuca plik; timeout, niedostępność, błędna lub ucięta odpowiedź pozostawiają fail-closed. Odpowiedź skanera ani zawartość pliku nie trafiają do logów klienta.
- Limit skanowania 20 s dla całej operacji, odpowiedź do 4096 bajtów, strumień do 50 MB. Istniejące limity uploadu, dekodowanie i usuwanie metadanych pozostają aktywne.
- VPS ma 3814 MiB RAM. ClamAV ma limit 2560 MiB, 1 CPU, MaxThreads 2 i ConcurrentDatabaseReload no. Podczas przeładowania bazy sygnatur nowe skany mogą zostać chwilowo zablokowane; API i odczyt floty nadal działają, a stare zdjęcie nie jest zastępowane przy awarii.

## Uruchomienie i cofnięcie

Standardowy deploy uruchamia ClamAV, inicjalizuje wolumen przed API i zachowuje dotychczasowe readiness, backup bazy i rollback. Skaner nie jest bramą startu API; przed załadowaniem sygnatur upload zwraca niedostępność kontroli bezpieczeństwa.

Po wdrożeniu sprawdzić health ClamAV, realny skan syntetycznego czystego pliku i kontrolnej sygnatury testowej, upload JPG/PNG/WebP oraz zachowanie starego zdjęcia przy zatrzymanym skanerze. Nie używać danych klientów w dowodach. Produkcyjnych wyników nie deklarować przed wykonaniem.

Rollback do poprzedniego wydania wyłącza nowe zapisy, ale nie usuwa wolumenów. Nie używać docker compose down -v. Nowy wolumen włączyć do istniejącego planu spójnych kopii bazy i plików SCRUM-84; uruchomienie ClamAV nie oznacza odbioru pełnego backupu off-site ani retencji.

Źródła: [ClamD INSTREAM](https://docs.clamav.net/manual/Usage/ClamdProtocol.html), [oficjalny obraz i pamięć](https://docs.clamav.net/manual/Installing/Docker.html).

## Wykonane sprawdzenia 11.12.2026

- ruff check . i ruff format --check .: PASS. Lokalne pytest: PASS; testy wymagające TEST_DATABASE_URL pominięte. Osiem przypadków protokołu ClamD sprawdza poprawny wynik, wykrycie, ucięte/błędne odpowiedzi i timeout.
- Na VPS uruchomiono wyłącznie usługę ClamAV oraz przygotowano pusty wolumen uploads (10001:10001, 0700). ClamAV ma status healthy. Dwukrotne ponowienie inicjalizacji wolumenu: PASS (uid/gid 10001, 0700). Kontrola PING używa IPv4, ponieważ localhost w tym obrazie wybierał IPv6, na którym daemon nie nasłuchuje.
- Rzeczywisty klient INSTREAM uruchomiony w istniejącym kontenerze API: syntetyczny czysty plik → clean; standardowa sygnatura testowa EICAR → rejected. Pliki tymczasowe automatycznie usunięto; nie testowano danych klientów.
- Pełny compose przeszedł docker compose config --quiet z konfiguracją VPS. Działające API nie zostało przełączone na kod gałęzi. Aktywacja zapisu i test w widoku Pojazdy oczekują na review, merge i wdrożenie tej zmiany oraz poprawki Safari PR #307.
- Odbiornik /usr/local/sbin/fleet-flow-deploy jest instalowany osobno: po review należy zaktualizować go z zatwierdzonego commita według infra/deploy/README.md. Samo opublikowanie zmiany deploy.sh nie aktualizuje zainstalowanego odbiornika.

Ten przyrost nie zamyka SCRUM-202. Szyfrowanie danych w spoczynku, retencja/usuwanie według decyzji SCRUM-198/94, threat model całego przepływu PDF/obrazów i odbiór spójnego backup/restore SCRUM-84 pozostają otwarte. Samo podłączenie skanera i volume nie potwierdza pełnego dopuszczenia produkcyjnych dokumentów.
