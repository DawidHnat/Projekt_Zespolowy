# SCRUM-184 — wiadomości konta

Data: 03.12.2026. Wykonanie: Codex na polecenie Jakuba Czai.
Baza: `a1c396f21d3cabcfc255d044412b16311c9d2d77`.
Dokładny SHA przyrostu oraz wyniki CI zapisuje opis PR i komentarz w Jira.

## Zakres

Wspólny HTML i równoważny plain text dla aktywacji konta, resetu hasła,
potwierdzenia nowego adresu oraz informacji o zmianie hasła. Bez nowych
zależności, migracji, zmian transportu SMTP, odbiorców, tokenów i sesji.
Informacja o zmianie hasła celowo nie ma przycisku ani wymyślonego linku odzyskiwania.
Stopka zawiera nazwę projektu i kontakt przez administratora zespołu;
nie dodaje fikcyjnych danych firmy.

Układ tabelowy do 600 px, podstawowe style inline, systemowe fonty,
tekstowa marka zamiast obrazka wymagającego pobrania. Link awaryjny
w HTML i pełny URL w plain text. Wrapper MSO i dodatkowe odstępy
przycisku dla starszego Outlooka. Zaokrąglenia są dekoracyjne.
Czytelność nie zależy od ich obsługi.

Marka, stopka i ważność linku leżą na tej samej powierzchni co treść:
w próbie Outlooka na Macu automatyczne przekształcenie jasnoszarych teł
dawało nierówny kontrast. Usunięto osobne tło pola ważności, a stopkę
i markę przeniesiono do karty. Nie wymuszamy motywu skrzynki odbiorcy.

## Powtórzenie prób bez SMTP

Z katalogu `backend/`, po zainstalowaniu `requirements-dev.txt` w osobnym venv:

```bash
python -m app.integrations.mail.preview --output-dir /tmp/fleet-mail-preview
ruff check .
ruff format --check .
pytest
```

Generator nie czyta `.env` ani sekretów i przechwytuje `_send`.
Zapisuje cztery komplety HTML, TXT i EML wyłącznie na danych syntetycznych.
Pliki EML można otworzyć w kliencie pocztowym bez importowania do skrzynki
i bez wysyłania. Adresy `.invalid` i token `synthetic-preview-only` nie działają.

Z głównego katalogu repozytorium, z zależnościami `frontend/npm ci`
i zainstalowanym Chromium Playwright:

```bash
node scripts/check_account_email_layout.mjs /tmp/fleet-mail-preview /tmp/fleet-mail-layout
```

Skrypt blokuje wszystkie żądania sieciowe. Sprawdza cztery warianty,
szerokości 320/390/800 px oraz pełny HTML, brak bloków CSS i powiększenie
tekstu do 200%. Weryfikuje brak poziomego przewijania, ograniczenie karty,
klawiaturę, cel dotykowy przycisku co najmniej 44 px i brak zewnętrznych zasobów.
Axe sprawdza rzeczywisty HTML przed dodaniem testowego powiększenia czcionek.
To próby przeglądarkowe, nie emulator silnika Word ani sanitizatora Gmaila.

## Wyniki lokalne

Środowisko: macOS, Python 3.13, zależności z `requirements-dev.txt`,
PostgreSQL wyłącznie `127.0.0.1:55804/fleet_flow_test_scrum184`,
Node 22.18.0, Playwright 1.65.1 / Chromium 1255.
Backend uruchomiono w dodatkowej piaskownicy blokującej pozostałą sieć
i odczyt katalogu domowego. Żadnej rzeczywistej wysyłki lub integracji.

| Próba | Oczekiwany wynik | Rzeczywisty wynik |
| --- | --- | --- |
| Ruff check i format | Brak naruszeń | PASS |
| Pełny backend z lokalnym PostgreSQL | Brak regresji, także auth i migracje | PASS: 432 testy, 1 pominięty |
| MIME / escapowanie / równoważność / poprawne i odrzucone URL | Poprawny UTF-8 multipart/alternative, bez zmiany URL | PASS: 17 nowych testów, wliczonych wyżej |
| Macierz układu + axe WCAG A/AA | Czytelny układ bez overflow i naruszeń wykrywalnych przez axe | PASS: 36 przypadków, [wyniki JSON](layout-results.json) |
| Frontend `npm test` | Bez regresji | PASS: 85 testów |
| Frontend `npm run build` | Typecheck i build poprawne | PASS; istniejące ostrzeżenie o dużym bundlu |
| Outlook Mac 16.115.2 (16.115.26112215), lokalny EML aktywacji | Czytelne CTA, treść, marka i stopka w jasnym oraz ciemnym podglądzie | PASS: oglądnięto oba tryby po korekcie kontrastu; linków nie otwierano |
| Gmail web / Android / iOS | Odbiór natywnego klienta | NOT RUN; nie wysyłano poczty |
| Klasyczny Outlook Windows / Word | Odbiór silnika Word, także skalowanie DPI | NOT RUN; brak środowiska Windows do tej próby |

Pominięty test pełnego zestawu jest istniejącą próbą odtwarzania backupu
wymagającą Docker. Nie zastępujemy jej deklaracją PASS.
Testy renderowania oraz testy SMTP używają atrap. Zgodność całej rodziny
Gmail/Outlook nie jest potwierdzona wyłącznie przez PASS Chromium lub Outlook Mac.

## Podglądy syntetyczne

Desktop — aktywacja, 800 px:

![Aktywacja konta na desktopie](desktop.png)

Telefon — potwierdzenie adresu, 320 px, usunięte bloki CSS:

![Potwierdzenie adresu na małym ekranie bez media queries](mobile-inline.png)

## Źródła ograniczeń klientów

- [Dokumentacja CSS Gmail](https://developers.google.com/workspace/gmail/design/css):
  podstawowy układ oparto na inline CSS; media queries wyłącznie poprawiają odstępy.
- [Dokumentacja silnika Word w Outlook](https://learn.microsoft.com/en-us/troubleshoot/outlook/user-interface/formatting-lost-when-editing-the-htmlbody-property):
  tabela MSO ma osobny wrapper, bez flex/grid i zależności od fontów internetowych.

## Dalszy odbiór

Niezależne review i zielone wymagane CI pozostają warunkami merge.
Nie zatwierdzamy własnego PR. Natywny Gmail i Outlook Windows pozostają
jawnie niesprawdzone; przed deklaracją ich odbioru należy obejrzeć syntetyczne
wiadomości w tych klientach, a każdą rzeczywistą wysyłkę osobno uzgodnić.
Nie jest to odbiór dostarczalności, spamu, konfiguracji VPS ani całych SCRUM-48/49.
