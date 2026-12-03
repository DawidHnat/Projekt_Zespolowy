# SCRUM-173 — stabilny nagłówek Pojazdów

## Zmiana i odbiór

Nagłówek ma stały obszar akcji. Przycisk Edytuj układ zastępują opcje,
reset, anulowanie i zapis. Wszystkie mają nazwy dostępne, podpowiedzi oraz
44 × 44 px. Na telefonie wiersz akcji jest obecny także przed edycją.
Zakres, zaznaczenie widocznych i presety są w dialogu Opcje kafelków.
Escape/Gotowe zamykają dialog bez odrzucania szkicu. Własny rozmiar
prowadzi do istniejących suwaków; zaznaczenie trwa między stronami i filtrami.

Wyszukiwanie, status, archiwum i sortowanie dzielą jeden rząd na desktopie.
Na wąskim ekranie przechodzą do kolejnych rzędów. Przycisk dodania auta
pozostaje na miejscu, ale podczas edycji jest nieaktywny. Stały opis galerii
nie zmienia wysokości po wejściu w edycję.

Zapis układu korzysta z istniejącej kolejki zapisów preferencji. Automatyczny
zapis filtrów nie zmienia nazwy ani aktywności jego przycisku. Błąd zachowuje
szkic, a Ponów zapis ponawia właśnie szkic układu, jeśli edycja nadal trwa.
Stan zapisywania jest ogłaszany bez dodatkowego wiersza w nagłówku.
Nie zmieniono API, uprawnień, schematu preferencji ani konfiguracji serwera.

## Automatyczna regresja

`frontend/e2e/vehicle-header.spec.ts` mierzy położenie i rozmiar nagłówka,
początek galerii oraz scroll (tolerancja geometrii 1 px). Sprawdza wejście,
zakres, zaznaczenie/wyczyszczenie, Escape, reset, anulowanie i zapis;
sprawdza fokus i brak poziomego przepełnienia. Macierz: 360, 390, 768,
1280 i 1440 px, oba motywy oraz oba materiały. Osobny scenariusz sprawdza
503 przy zapisie i trwałość zmienionego rozmiaru po ponowieniu.

Regresja `bulk-layout.spec.ts` sprawdza wybór między stronami i filtrami,
presety i suwaki, całą flotę (także przyszłe auta), anulowanie, zapis oraz
izolację kont. `vehicle-personalization.spec.ts` obejmuje zdjęcia, rozmiary
minimalne i gesty na telefonie. Testy korzystają wyłącznie z syntetycznych
danych i dedykowanej lokalnej bazy `fleet_flow_test_e2e`; połączenia poza
127.0.0.1 są blokowane w testach przeglądarkowych.

Polecenia bazowe:

```sh
npm --prefix frontend test
npm --prefix frontend run build
cd frontend
# E2E_PYTHON i E2E_DATABASE_URL wskazują własne środowisko testowe.
npm run test:e2e -- bulk-layout.spec.ts vehicle-personalization.spec.ts vehicle-header.spec.ts
```

Wyniki wykonania i ograniczenia są zapisane w PR oraz Jirze. Test autora
nie zastępuje niezależnego review. Ręczna regresja wspólnego wydania
pozostaje częścią QA sprintu. Sprawdzić również powiększenie przeglądarki
200%, obsługę klawiaturą i przywrócenie fokusu; zmiana szerokości viewportu
w Playwright nie jest sama w sobie dowodem testu natywnego zoomu Safari.

## Integracja i wydanie

Gałąź powstała z `main` a1c396f21d3cabcfc255d044412b16311c9d2d77.
PR #227 (SCRUM-188) również dotyka galerii i nagłówków. Przy integracji
zachować jego sortowanie Własna kolejność i przeciąganie, a z tej zmiany
stały pasek akcji, dialog opcji oraz sortowanie w rzędzie filtrów.
Po pierwszym merge odświeżyć drugą gałąź i ponowić wymagane kontrole.
Nie przenosić automatycznie wyników testów na rozstrzygnięte konflikty.

Niezależny reviewer: Jakub Nazarewicz lub Dawid Hnat. Po review i zielonym
CI merge do main kończy zadanie implementacyjne; widoczność na fleet-flow.pl
wymaga udanego standardowego wdrożenia i sprawdzenia wersji. Nie deklarujemy
wdrożenia ani odbioru QA na podstawie samego lokalnego testu.

## Wyniki autora — 03.12.2026

- npm test: 85/85; npm run build: PASS (TypeScript i Vite).
- Chromium: 36/36 scenariuszy desktop/mobile dla nagłówka, zbiorowej edycji
  i personalizacji; dodatkowo ponowienie zapisu po 503 w obu profilach: PASS.
- WebKit: 11/11, pełna macierz nagłówka i ponowienie po 503: PASS.
- Natywne Safari, lokalny build i syntetyczne konto: wejście w edycję,
  dialog opcji, Escape, jawny powrót fokusu oraz zapis z powrotem do Edytuj
  układ: PASS. Powiększenie 200% potwierdzone w menu strony Safari;
  te same akcje klawiaturą i myszą działają przy tym powiększeniu.
- Wizualnie obejrzano zrzuty Playwright 390/1440 px. Natywnego zrzutu Safari
  nie udało się pobrać przez narzędzie; nie przypisujemy temu testowi
  pomiaru geometrii. Pomiar do 1 px wykonuje osobno Playwright.

To wyniki lokalne. Stan wymaganych CI, aktualny SHA i niezależny review
pozostają w PR #261; nie są zastąpione powyższą listą.
