# SCRUM-193 — rejestr kart paliwowych

Pierwszy etap SCRUM-43 łączy podgląd SCRUM-82 z API SCRUM-192. Importy
SCRUM-74/75 i analityka SCRUM-76 pozostają osobnym zakresem. Nie używa
WEBFLEET do pobierania kart ani danych demonstracyjnych w produkcie.

## Zakres odbioru

- Lista/kafelki, operator (oddzielony od stacji), nazwa, unikalny wewnętrzny
  identyfikator, końcówka tekstowa z zerami, status i opcjonalna ważność.
- Rodzaje: pojazd, kanister, inne. Jedna karta ma najwyżej jedno aktualne
  przypisanie do pojazdu; pojazd może mieć wiele kart. Kanister/inne nie
  wymagają fikcyjnego pojazdu. Odpięcie/archiwizacja zamyka okres historii;
  przywrócenie nie przywraca dawnego przypisania.
- Serwerowe wyszukiwanie, filtry, sortowanie i paginacja obejmują cały wynik.
  Brak daty nie oznacza wygaśnięcia. Brak kart, błąd i ładowanie są jawne.
- Administrator/editor zmienia metadane; viewer tylko czyta. Każde konto
  personalizuje własny układ przez API preferencji. Profile desktop/compact
  mają osobne widoki, kolumny, rozmiary i kolejność. Zapis/Anuluj/Reset;
  Reset dotyczy bieżącego profilu i wymaga zapisu. Nie zmienia Pulpitu/Pojazdów.
- Awaria zapisu zachowuje szkic metadanych. Konflikt wymaga jawnego odczytu
  aktualnego zapisu, porównania ze szkicem i ponownego zapisu. Konflikt układu
  zachowuje zmieniane profile, pobierając pozostałe z aktualnej wersji.

## PIN

Normalne rekordy, podgląd, formularze i układ nie przyjmują PIN-u. Panel
administratora jest osobnym komponentem. Ujawnienie wymaga jawnego POST;
ukrycie następuje po 20 s, utracie fokusu okna, ukryciu karty, zamknięciu
szczegółów i zmianie konta. Brak automatycznego schowka. Pole jest czyszczone
po próbie zapisu także przy błędzie; PIN nie jest zachowywany jako szkic.
Audyt ujawnienia zawiera wyłącznie metadane, nigdy PIN.

Zewnętrzne klucze opisuje [SCRUM-192](SCRUM-192.md). Konfiguracja wdrożenia
ma osobny SCRUM-194; bez klucza rejestr działa, a panel pokazuje niedostępność
magazynu. Klucza nie ma w repozytorium ani domyślnej konfiguracji produktu.

## Weryfikacja 2.12.2026

- `npm test`: 83 PASS; `npm run build`: PASS.
- Playwright: 26 PASS (desktop/mobile): nowy rejestr 18, podgląd 4,
  regresja aktywnych modułów i preferencji 4.
- Tworzenie z przypisaniem, `0012`, wygasła data, odczyt po przeładowaniu;
  awaria 503, konflikt 409, zachowanie szkicu, archiwizacja/przywrócenie;
  prywatny układ, anulowanie, reset, zapis i konflikt profili; filtry/paginacja;
  cykl PIN-u administratora i brak PIN-u w zwykłym API.
- Axe WCAG A/AA, jasny/ciemny, klasyczny/szkło, długie nazwy, telefon,
  klawiatura i Escape. Pomiary kontrastu wykonywane po ograniczeniu animacji,
  aby przejściowy kolor nawigacji nie był odczytywany jako stan końcowy.
- Backend: `ruff check .`, `ruff format --check .`, `pytest` na dedykowanej
  lokalnej bazie PostgreSQL. Brak żywego WEBFLEET/SMTP.

Test PIN-u nie zapisuje screenshotów/trace/wideo i ukrywa wartość przed
asercją wyniku. Jawne screenshoty testów dostępności zawierają wyłącznie
syntetyczne metadane. Cały fixture E2E jest opt-in i wymaga dedykowanej
lokalnej bazy `fleet_flow_test_e2e`; tymczasowy klucz powstaje w pamięci
procesu testowego, poza konfiguracją produktu.

PR jest zależny od SCRUM-192, dalej SCRUM-82 i stosu SCRUM-41. Po scaleniu
poprzednika należy przestawić bazę na `main`. Wymagane niezależne review
i zielone CI; implementacja nie stanowi dowodu wdrożenia.

## Poprawki po przeglądzie — 11.12.2026

Zmiana strony historii czyści poprzedni wynik przed odczytem. Po awarii nie
pokazuje starych wpisów pod numerem nowej strony; ponowienie dotyczy żądanej
strony. Regresja odtwarza błąd 503 strony 2 i sprawdza skuteczne ponowienie.
Na telefonie wyszukiwanie i status są nad listą; pozostałe filtry znajdują
się w natywnym rozwijanym panelu z licznikiem aktywnych ustawień. Zamknięcie
panelu zachowuje filtry. Pierwsza karta jest dostępna na pierwszym ekranie
390×844; kontrolki pozostają dostępne z klawiatury.

Walidacja autora (agent na polecenie Jakuba): npm test 111 PASS, build PASS,
Playwright kart paliwowych 24/24 PASS, desktop/mobile, z axe dla obu motywów
i materiałów. Dane syntetyczne, bez sekretów w zrzutach. Końcowy SHA i pełne
CI wskazuje PR #282; wyniki lokalne nie zastępują niezależnego review.
