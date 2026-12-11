# SCRUM-190 — widok serwisu olejowego

Zależność: backend SCRUM-189 / PR #228. Sam frontend nie zamyka SCRUM-41.
Wejście **Serwis** otwiera listę prawdziwych pojazdów z API. Domyślna kolejność
pilności oraz filtry/wyszukiwanie są globalne, przed paginacją 10/25/50/100.
Brak wspólnego zdjęcia zastępuje ikona pojazdu; lokalne zdjęcie przeglądarki
nie jest przedstawiane jako współdzielone zdjęcie kartoteki.

Interwały i wymiany zmienia admin/editor. Viewer ma historię i odczyt.
Potwierdzenie wymiany wymaga rzeczywistej daty z DatePicker i przebiegu.
Data domyślna to polski dzień, domyślny odometr pochodzi z API z czasem odczytu;
przy braku nie podstawiamy zera. Korekta nie aktualizuje surowej telemetrii.
Szkic pozostaje po błędzie; identyczne ponowienie używa tego samego request_id,
również po utracie odpowiedzi po zapisie. Po 409 trzeba jawnie odczytać bieżący
stan, sprawdzić różnice i ponowić zapis; pola szkicu pozostają.

Lista odświeża się według wspólnego pollingu z pauzą poza widoczną/online kartą,
backoffem i anulowaniem nieaktualnego odczytu. Historia ma niezależne strony.
Wspólne tokeny, WidgetFrame, EmptyState, ErrorText, ListPagination i DatePicker.
Nie dodawano nowego kafelka Pulpitu ani trwałych ID układu.

Automatyczne przypadki w `frontend/e2e/service.spec.ts`:

- Wpis z opóźnieniem: źródło 112433, poprzedni serwis 100000, faktyczna wymiana
  przy 111000 wczoraj → 1433 km od wymiany po zapisie i odświeżeniu.
- Serwer przyjął zapis, ale odpowiedź ginie: ponowienie nie mnoży historii.
- Błąd 503 zachowuje szkic interwału; konkurencyjna zmiana daje 409;
  jawny odczyt wersji i świadomy retry zachowują wartości wpisane w formularz.
- Viewer, pusta historia/wynik wyszukiwania, błąd listy i powrót do odczytu.
- Jasny/ciemny motyw, axe, brak poziomego overflow, fokus dialogu i Escape,
  profile Chromium 1440×1000 i 390×844.

Lokalnie 2.12.2026: 14/14 prób serwisu PASS oraz 4/4 regresji zapowiedzi
modułów, łącznie 18/18. Oba materiały (klasyczny/szkło) i oba motywy. Poprzedni test zapowiedzi modułów
zaktualizowano: Serwis jest aktywny; planowane pozostają Karty paliwowe.
Ręczne Safari/fizyczny telefon i przekrojowa regresja wydania pozostają w
zbiorczym QA sprintu. Te wyniki nie potwierdzają testu na fizycznym urządzeniu,
wdrożenia ani niezależnego review. Brak żywego WEBFLEET/SMTP i danych firmy.
