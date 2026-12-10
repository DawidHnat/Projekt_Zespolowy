# SCRUM-196 — wyszukiwanie i paginacja kart

CI PR #229 (`46890039964`, desktop shard 2/2) wykryło powrót ze strony 2
na stronę 1 w teście filtrów kart. PR #229 jest już scalony do gałęzi
`feat/SCRUM-189-oil-service-api` jako `33d751f`; naprawa ma osobny PR.
Historyczny wynik CI poprzedniego commita pozostaje dowodem regresji.

## Przyczyna i poprawka

Efekt wyszukiwania uruchamiał przy montowaniu timer 250 ms, który zawsze
ustawiał stronę 1. Szybka zmiana strony przed jego wykonaniem była cofana,
mimo że zapytanie nadal było puste. To samo działo się po dodaniu samych
spacji do pustego wyszukiwania.

Timer jest teraz uruchamiany wyłącznie, gdy `search.trim()` różni się od
zastosowanego zapytania `q`. Rzeczywista zmiana lub wyczyszczenie zapytania
nadal ustawia stronę 1. Zmiana stron, filtrów, rozmiaru strony i odświeżanie
korzystają z istniejącego API i mechanizmu pollingu.

## Weryfikacja 2.12.2026

- Nowy test z zatrzymanym zegarem odtwarza błąd przed poprawką:
  po przejściu na stronę 2 i przekroczeniu terminu timera ręczne odświeżenie
  wysyłało `page=1` zamiast `page=2` (FAIL).
- Ten sam test po poprawce oraz pierwotny test filtrów/paginacji:
  **4 PASS**, Chromium desktop/mobile z lokalnym syntetycznym PostgreSQL/API.
- Test sprawdza zapytanie wysłane do serwera i wynik listy: początkowy timer
  oraz same spacje zachowują stronę 2; prawdziwe zapytanie i jego wyczyszczenie
  resetują stronę do 1. Nie polega na chwilowo widocznych starych rekordach.
- `npm test`: **83 PASS**; `npm run build`: **PASS**; `git diff --check`: PASS.

Nie zwiększono timeoutów, nie dodano retry ani pominięć. Nie zmieniono
oczekiwanych liczebności. Testy korzystają wyłącznie z syntetycznych kart;
PIN nie jest ujawniany ani zapisywany w artefaktach. Brak zmian backendu,
kontraktów i żywych integracji. Pełne CI oraz niezależny review obowiązują
przed dostarczeniem poprawki do `main`.
