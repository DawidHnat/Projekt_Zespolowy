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

## Aktualizacja gałęzi po konflikcie — 04.12.2026

Do gałęzi PR #261 dołączono `main` 4572057a90db4a9cff0fb8b32a4d9d441b303433.
Konflikty obejmowały `vehicle-gallery.css` i `VehicleCardsPage.tsx`.
Zachowano stały pasek i dialog opcji SCRUM-173 oraz własną kolejność,
uchwyty przeciągania i zapis kolejności SCRUM-188. Jedyny wybór sortowania
pozostaje w rzędzie filtrów i zawiera opcję Własna kolejność.
Opis przestawiania jest stały również podczas edycji rozmiarów, aby jego
zawijanie nie przesuwało galerii przy zmianie trybu.

Nowy scenariusz w `vehicle-header.spec.ts` łączy własną kolejność z wejściem
w edycję, dialogiem zakresu, resetem, anulowaniem i zapisem przy szerokościach
360/390/768/1280/1440 px. Sprawdza też ukrycie uchwytów kolejności podczas
edycji rozmiarów i zachowanie wybranego sortowania po zapisie.
Przed pomiarem czeka na zakończenie odczytu listy, a po wyborze sortowania
na jego automatyczny zapis. Nie miesza przejściowego komunikatu odświeżania
listy z geometrią zakończonej operacji edycji.
Test trwałości kolejności w `workspace-ui.spec.ts` czeka teraz na zapis
konkretnego pierwszego ID, sortowania i wyczyszczonego filtra na koncie przed
przeładowaniem strony. Wcześniej reload mógł wyprzedzić odroczony zapis filtra
i ponownie zawęzić wynik do poprzedniego wyszukiwania.

Weryfikacja lokalna po rozwiązaniu konfliktów:

- `npm test`: 85/85; `npm run build`: PASS.
- Chromium desktop/mobile: 40/40 scenariuszy nagłówka, zbiorowej edycji
  i personalizacji. Osobny końcowy przebieg `workspace-ui.spec.ts`: 6/6 PASS,
  w tym zapis, przeciąganie, filtrowanie, reload i drugie urządzenie.
- WebKit: 12/12 scenariuszy nagłówka, obu motywów i materiałów, 503/retry
  oraz własnej kolejności z edycją rozmiarów.
- Nowa regresja własnej kolejności: dodatkowe trzy powtórzenia na każdy
  profil Chromium desktop/mobile, 6/6 PASS.
- Backend: `ruff check .` i `ruff format --check .` PASS;
  `pytest`: 458 PASS, 1 pominięty.
- Kontrola lokalnych linków: 93 pliki Markdown, PASS.

Testy wykonano na odrębnych lokalnych bazach syntetycznych. Obejrzano zrzuty
Chromium 390 i 1440 px. WebKit jest automatycznym testem silnika; nie wykonano
ponownego ręcznego odbioru natywnego Safari. Aktualne wymagane CI i review
pozostają warunkiem scalenia PR.
