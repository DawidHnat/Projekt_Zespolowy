# Import raportów XLSX w ewidencji

Edytor otwiera Ewidencję przebiegu → Importuj przejazdy z XLSX. Wybiera do
20 raportów WEBFLEET, do 5 MB każdy i 20 MB łącznie. Obsługiwany jest istniejący
format 11 kolumn oraz rok 2026. Pliki nie są zapisywane jako publiczne załączniki.

Podgląd pokazuje nowe i wcześniej zapisane przejazdy, pozycje poza rokiem,
problemy dystansu, dopasowania i błędne wiersze. Edytor może wskazać pojazd
lub świadomie pominąć wiersz; po zmianie musi ponownie przygotować podgląd.
Raport z niepoprawnymi nagłówkami wymaga poprawienia pliku źródłowego.
Import nie tworzy nowych kierowców ani śladu GPS.

POST `/api/v1/trips/file-imports/preview` i `/commit` wymagają sesji edytora
oraz poprawnego Origin. JSON zawiera `files` (base64 bez nazw), `mapping`
(etykieta pojazdu → UUID) i `omitted` (numer pliku od 1 oraz wiersza arkusza).
Zapis wymaga `expected_plan` z aktualnego podglądu. API ogranicza strumień
żądania do 28 MB przed parsowaniem JSON i zachowuje limity parsera XLSX.
Nie zwraca treści niepoprawnego żądania w błędzie walidacji.

Testy syntetyczne obejmują podgląd bez zapisu, ponowienie bez duplikatów,
brak dystansu, nakładające się przejazdy, jawne pominięcie, zmianę planu,
dopasowanie spoza źródła, limity, Origin i role. Playwright sprawdza
rzeczywisty XLSX → podgląd → zapis PostgreSQL → ewidencję, a także awarię
zapisu i zachowanie pliku, na desktopie i telefonie. Nie korzysta z żywego
WEBFLEET ani SMTP i nie zawiera danych klienta.
