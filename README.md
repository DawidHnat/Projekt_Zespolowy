## Fleet-Flow

Fleet-Flow to aplikacja webowa wspierająca zarządzanie flotą pojazdów, wykorzystująca dane z systemu WEBFLEET.connect.

Celem projektu jest stworzenie prostszego, czytelniejszego i bardziej funkcjonalnego interfejsu do najczęściej wykorzystywanych danych flotowych. Aplikacja ma umożliwiać szybki dostęp do informacji potrzebnych w codziennym zarządzaniu flotą oraz ograniczyć konieczność korzystania z dodatkowych narzędzi do analizowania, filtrowania i przygotowywania danych.

## Problem

System Webfleet udostępnia dużą ilość danych dotyczących pojazdów i ich użytkowania, jednak dla zwykłego użytkownika dostęp do części informacji jest mało intuicyjny.

Najważniejsze problemy, które chcemy rozwiązać:

- skomplikowany i mało czytelny interfejs;
- trudny dostęp do często wykorzystywanych danych;
- ograniczone możliwości wygodnego filtrowania i sortowania informacji;
- konieczność przechodzenia między wieloma widokami w celu uzyskania potrzebnych danych;
- ograniczone możliwości dostosowania interfejsu do potrzeb użytkownika;
- niewygodne przygotowywanie danych dotyczących historii przejazdów;
- mało praktyczna forma części raportów generowanych bezpośrednio w Webfleet.

Fleet-Flow ma uprościć pracę z danymi flotowymi poprzez prezentowanie najważniejszych informacji w czytelnych i łatwo dostępnych widokach.

Aplikacja ma również ułatwić pracę z historią przejazdów. Użytkownik będzie mógł przypisywać do przejazdów ich cel oraz dodatkowy opis, co pomoże w przygotowywaniu ewidencji przebiegu pojazdów oraz dokumentacji wykorzystywanej do celów rozliczeniowych i podatkowych.

Fleet-Flow nie zastępuje systemu Webfleet, lecz wykorzystuje jego dane i przedstawia je w prostszej oraz bardziej dopasowanej do codziennej pracy formie.

## Użytkownik

Głównym użytkownikiem aplikacji jest **kierownik floty**.

Potrzebuje on przede wszystkim szybkiego dostępu do informacji pozwalających:

- sprawdzić liczbę kilometrów przejechanych przez pojazd w wybranym okresie;
- kontrolować aktualne położenie i status pojazdów;
- sprawdzić, czy pojazdy są użytkowane zgodnie z przeznaczeniem;
- analizować historię przejazdów;
- kontrolować czas pracy i sposób użytkowania pojazdów;
- analizować ekonomiczność użytkowania floty;
- uzupełniać cele oraz opisy przejazdów;
- przygotowywać dane potrzebne do ewidencji przebiegu pojazdów;
- szybciej przygotowywać zestawienia i raporty.

## Trzy najważniejsze funkcje

### 1. Lista i mapa floty

Aplikacja umożliwi wyświetlanie czytelnej listy pojazdów oraz ich aktualnego położenia na wspólnej mapie.

Podstawowe informacje o pojeździe będą obejmować między innymi:

- nazwę lub numer rejestracyjny;
- pozycję GPS;
- aktualny status;
- prędkość;
- przebieg.

Pojazdy będą oznaczone na mapie w sposób pozwalający na ich łatwe rozpoznanie również przy większym oddaleniu widoku.

Lista pojazdów ma być czytelna, łatwa do filtrowania oraz dostępna bez konieczności przechodzenia pomiędzy wieloma ekranami.

### 2. Szczegóły, historia pojazdu i ewidencja przebiegu

Po wybraniu pojazdu użytkownik będzie mógł zobaczyć jego podstawowe dane, historię przejazdów oraz informacje potrzebne do prowadzenia ewidencji przebiegu pojazdu.

Widok ma umożliwiać szybkie sprawdzenie między innymi:

- podstawowych informacji o pojeździe;
- historii tras;
- daty i czasu przejazdu;
- miejsca rozpoczęcia i zakończenia trasy;
- przejechanego dystansu;
- przebiegu pojazdu;
- postojów;
- celu przejazdu;
- dodatkowego opisu przejazdu.

Użytkownik będzie mógł uzupełniać cel i opis przejazdu.

Pozwoli to łatwiej przygotowywać dane wykorzystywane przy tworzeniu ewidencji przebiegu pojazdu oraz dokumentacji potrzebnej do celów rozliczeniowych i podatkowych.

Docelowo aplikacja może również umożliwiać generowanie czytelnego raportu ewidencji przebiegu za wybrany okres.

### 3. Analityka i alerty

Aplikacja będzie prezentować dane potrzebne do analizy wykorzystania i ekonomiczności floty.

Użytkownik będzie mógł korzystać z czytelnych zestawień oraz alertów uruchamianych po spełnieniu określonych warunków.

Przykładowe zastosowania:

- analiza liczby przejechanych kilometrów;
- analiza wykorzystania pojazdów;
- analiza ekonomiczności użytkowania floty;
- porównywanie danych pomiędzy pojazdami;
- wykrywanie nietypowego sposobu użytkowania pojazdu;
- kontrolowanie wybranych parametrów pojazdów;
- informowanie użytkownika o określonych zdarzeniach lub przekroczeniach;
- tworzenie zestawień dla wybranego okresu.

## Zespół i role

| Osoba | Rola lub role |
|---|---|
| Jakub Czaja | Lider / Product Owner, Developer |
| Dawid Hnat | Infrastruktura, Developer |
| Jakub Nazarewicz | Developer |
| Marcel Głowacki | QA, Developer |

Jedna osoba może pełnić więcej niż jedną rolę. Każda z czterech wymaganych ról ma przypisanego właściciela.

## Technologie

Planowany stos technologiczny projektu:

- **Frontend:** React + TypeScript
- **Backend:** Python + FastAPI
- **Baza danych:** PostgreSQL
- **Mapa:** Mapbox
- **Integracja danych:** WEBFLEET.connect
- **Repozytorium:** GitHub
- **Zarządzanie projektem:** Jira
- **Środowisko deweloperskie:** VPS z systemem Linux

## Zakres MVP

Pierwsza wersja aplikacji skupia się na trzech głównych obszarach:

1. liście i mapie floty;
2. szczegółach, historii pojazdów i ewidencji przebiegu;
3. analityce i alertach.

W pierwszej wersji najważniejsze jest przygotowanie działającej podstawy aplikacji i integracji z danymi WEBFLEET.connect.

Bardziej rozbudowane raporty, dodatkowe możliwości personalizacji oraz kolejne moduły mogą być rozwijane w dalszych etapach projektu.

## Prototyp Sprintu 1

[Klikalny prototyp w Figmie](https://www.figma.com/proto/4EFjRAUbCoTjemZpQRVDu9?node-id=2-46&starting-point-node-id=2%3A46&scaling=scale-down)
obejmuje logowanie (SCRUM-16), listę i mapę floty (SCRUM-5) oraz aktualność
danych i synchronizację (SCRUM-15). Plik ma 25 edytowalnych ekranów i trzy
nazwane przepływy Sprintu 1. Aktualizacja z 21.10.2026 dopasowuje go do
szklanego widoku aplikacji z tapetą miasta, boczną nawigacją, modułami Pulpitu
i kafelkami pojazdów. Ustawienia i edycja układu mają podgląd; przyszłe moduły
są oznaczone jako „w przygotowaniu”. Przykładowe pojazdy i lokalizacje służą
wyłącznie prototypowi. Poprzednią wersję zachowano na stronie archiwalnej Figmy.

- [Plik źródłowy Figmy](https://www.figma.com/design/4EFjRAUbCoTjemZpQRVDu9)
- [Przepływy, ekrany i instrukcja przeglądu](docs/PROTOTYPE.md)
- [Historyjki MVP i podział dużych Story](docs/MVP_BACKLOG.md)
- [Odbiór zadania kursowego, linki i polecenia do oddania](docs/COURSE_SUBMISSION.md)
- [Gotowość zadań 3.2/4.2: dowody Sprintów 1/2 i prace do domknięcia](docs/COURSE_READINESS.md)
- [Przegląd Sprintu i PR-y — dowody kolejnego zadania](docs/SPRINT_REVIEW_SUBMISSION.md)
- [Scenariusz Review Sprintu 1](docs/SPRINT_1_REVIEW.md) i [retrospektywa do potwierdzenia przez zespół](docs/retro/sprint-1.md)

Udostępnienie pliku prowadzącemu oczekuje na podanie jego adresu e-mail.

## Uruchomienie lokalne

Administrator zarządza kontami w sekcji **Użytkownicy** (SCRUM-48). Nowe konto
oczekuje na aktywację przez adresata zaproszenia. Logowanie przyjmuje login
lub e-mail. [Macierz uprawnień i scenariusze odbioru](docs/qa/SCRUM-48.md).

**Profil** (SCRUM-49) otwiera się po kliknięciu własnej nazwy w menu
(`#profile`). Pokazuje dane konta, pozwala zmienić hasło, potwierdzić nowy
adres e-mail i wylogować wszystkie sesje. Nowy adres staje się aktywny
po potwierdzeniu linku z nowej skrzynki na swoim koncie.
[Zakres i scenariusze odbioru](docs/qa/SCRUM-49.md).

SCRUM-26 dodaje edycję celu i opisu zapisanych przejazdów: **Pojazdy → Szczegóły
(ikona informacji) → Podróże → dzień → przejazd**. Zapis ma autora, datę i
ochronę przed równoczesnym nadpisaniem; viewer ma tylko odczyt. Zamknięty dzień
historii i postoje zapisuje osobny importer operatora SCRUM-24. Widok wskazuje
pokrycie raportami, pokazuje ostatnie zapisane dane i zawiera pusty stan. [Scenariusze QA i zależność importera](docs/qa/SCRUM-26.md).

Frontend ma Pulpit, motywy, edytor układu, logowanie, listę i kafelki pojazdów
oraz Mapbox bez grupowania znaczników. Osobna strona Ustawień obejmuje wygląd,
tło i moduły. Wygląd, tło, układy Pulpitu/Mapy/Pojazdów oraz filtry, sortowanie
i limit listy zapisują się per konto przez backend (SCRUM-91/SCRUM-148) i
odtwarzają po zalogowaniu na innym urządzeniu. Import dawnych ustawień
przeglądarki jest oddzielną, jednorazową akcją w Ustawieniach; zwykłe logowanie
nie pyta o migrację, a zapis API ma kontrolę wersji. Własne tło jest
przechowywane na koncie. Zdjęcie pojazdu jest wspólne: zapisuje je API w
prywatnym magazynie po kontroli bezpieczeństwa i widzą je wszystkie konta.
Edycja Pojazdów pozwala zaznaczyć kilka kafelków i wspólnie zmienić ich rozmiar
lub wyrównać całą flotę. Wspólna paginacja galerii, tabeli i listy przy mapie
oferuje 10/25/50/100 elementów na stronę; mapa nadal pokazuje wszystkie
pasujące pojazdy z GPS.
[Zakres i procedura niezależnego QA preferencji SCRUM-91](docs/qa/SCRUM-91.md).
Kliknięcie pojazdu na mapie pokazuje mały podgląd; przycisk Szczegóły otwiera
panel z zakładkami Pojazd, Kierowca, Przegląd i Podróże.
Zakładka Podróże pokazuje zapisany zakres zdarzeń i postoje od pięciu minut.
Na pulpicie „Ostatnie przejazdy” pokazują po jednym najnowszym przejeździe
każdego aktywnego pojazdu z historią. Lista obejmuje wszystkie daty, od
najnowszego startu, z wyborem strony i liczby pojazdów na stronie.
„Alerty i aktywność” pokazują najpierw otwarte terminy OC i badań technicznych.
Kliknięcie terminu otwiera zakładkę Przegląd w karcie pojazdu.
Ewidencja przebiegu pokazuje cel oraz sumę za zakres dat wybranego pojazdu.
Przejazd przez północ jest liczony w okresie jego rozpoczęcia w Europe/Warsaw.
Widok podaje pokrycie raportami i ułatwia uzupełnienie brakującego celu.
Backend ma FastAPI, PostgreSQL, migracje, sesje i synchronizację pojazdów WEBFLEET.
Ma też API reguł dziennego dystansu i trwałych alertów z ochroną przed duplikatami
(SCRUM-31). Dystans obejmuje odebrane pomiary, z jawnym niepełnym pokryciem dnia;
zakładka Analityka porównuje dystans, liczbę przejazdów i dni z przejazdem
dla wybranego okresu i pojazdów. Pokazuje pokrycie zapisanej historii.
Widok Alerty umożliwia tworzenie, zmianę i wyłączanie reguł dla floty lub pojazdu,
a także listowanie i trwały odczyt per konto (SCRUM-32). Stan obsługi terminu OC
lub badania jest wspólny dla zespołu. Odczyt dotyczy tylko danego konta.
Sekcja Kierowcy ma listę/kafelki, ręczne formularze i historię wielu przypisań
(SCRUM-53). Kontakt i kategorie pochodzą z API, a układ jest lokalny dla konta;
ocena zgodności kategorii należy do SCRUM-70. Kierowcy nigdy nie są importowani
z WEBFLEET. Pozostałe
moduły historii i zestawień analitycznych są kolejnymi przyrostami.
Podstawa aplikacji jest scalona do `main`. Kolejne zadania rozpoczynamy
z aktualnego `main`; pozostały zakres i odbiór QA śledzimy w Jirze.

1. Skopiuj `.env.example` do lokalnego `.env` i uzupełnij wartości.
2. Uruchom bazę, migracje, utwórz konto i uruchom API według [backend/README.md](backend/README.md).
3. Uruchom frontend według [frontend/README.md](frontend/README.md).
4. `SYNC_ENABLED=true` włącza wspólny odczyt (domyślnie co 60 s; ustawienia
   `SYNC_INTERVAL_SECONDS`, `STALE_SECONDS` i `VITE_FLEET_POLL_INTERVAL_MS`
   opisano w plikach README backendu i frontendu). Mapbox używa publicznego
   `VITE_MAPBOX_TOKEN`; hasła źródła nigdy nie trafiają do przeglądarki.

- [Model i własność danych](docs/DATA_MODEL.md)
- [Przykłady kontraktu API](contracts/api-design.json)
- [Kolory, komponenty i moduły](docs/DESIGN_SYSTEM.md)
- [Podział katalogów](docs/STRUCTURE.md)
- [Rozpoczęcie pracy i zakres pierwszego PR](docs/GETTING_STARTED.md)
- [Zasady współpracy i PR](CONTRIBUTING.md)
- [Przepływ Scrum, role i zasady odbioru](docs/SCRUM_WORKFLOW.md)
- [Warunki ukończenia przyrostu](DEFINITION_OF_DONE.md)
- [Gotowość obu oddań kursowych i brakujące dowody](docs/COURSE_READINESS.md)
- [Polecenia dla agentów członków zespołu](docs/COURSE_AGENT_HANDOFFS.md)
- [Przegląd prywatności, korekta inwentarza i otwarte decyzje SCRUM-94](docs/privacy/SCRUM-94-acceptance.md)
- [Instrukcje dla agentów AI](AGENTS.md)

## Serwis olejowy

Widok **Serwis** używa zapisanych pojazdów i odczytów przebiegu, bez dodatkowego
pobierania WEBFLEET. Domyślne interwały 10 000 km/365 dni można ustawić osobno
dla auta. Pierwsza osiągnięta granica wymaga wymiany. Administrator i edytor
zapisują rzeczywistą datę/przebieg wymiany; viewer odczytuje listę i historię.
Późny wpis nie zeruje kilometrów w dniu wpisania, a starsza wymiana nie zastępuje
nowszej podstawy. Brak lub stary odometr pozostaje jawnym brakiem; znany termin
czasowy jest oceniany niezależnie. Historia, wersje i identyfikatory ponowień są
przechowywane w bazie. Pierwszy przepływ obejmuje olej; filtry, centrum alertów
i e-mail mają osobne zakresy. [API i migracja](docs/qa/SCRUM-189.md),
[scenariusze widoku](docs/qa/SCRUM-190.md).

## Serwer deweloperski

Aplikację rozwijamy lokalnie i na wspólnym VPS OVHcloud z Ubuntu:
`57.129.179.53` (`vps-9171bf52.vps.ovh.net`). Serwer udostępnia
[aplikację HTTPS](https://fleet-flow.pl/) oraz
[stronę wersji HTTP](http://57.129.179.53/) z siedmioznakowym SHA. Automatyczne
wdrażanie opisuje [PR #23](https://github.com/DawidHnat/Projekt_Zespolowy/pull/23).
Przy odbiorze potwierdzamy zgodność wersji serwera z aktualnym `origin/main`
według instrukcji oddania.
Cztery indywidualne konta zespołu
są utworzone i mają własne klucze publiczne. Po dodaniu trzech kluczy
14 października 2026 ponownie sprawdzono logowanie `jczaja51` z kodem `0`;
pozostałe trzy osoby muszą jeszcze wykonać testy ze swoich komputerów.

Automatyczne wdrożenie `main` działa pod
[adresem HTTPS serwera](https://fleet-flow.pl/).
21.10.2026 potwierdzono wersję `23dd927` zgodną z ówczesnym `origin/main`.
Po każdym kolejnym scaleniu zgodność należy sprawdzić ponownie.
Na VPS działają FastAPI, PostgreSQL i Caddy. Synchronizacja WEBFLEET jest
wyłączona; nie ma domyślnych kont ani haseł aplikacji. Publiczny
[adres HTTP](http://57.129.179.53/) pokazuje wersję i link do HTTPS.
3.11.2026 przełączono główną domenę `fleet-flow.pl` na VPS i potwierdzono
HTTPS, gotowość API oraz widok logowania na wersji `4ce144e`.
Przekierowania `www` i starego hostname oraz pełny odbiór konta/mapy
pozostają w [SCRUM-67](docs/qa/SCRUM-67.md).

- [Stan serwera i wymagane testy SSH](DEV_SERVER.md)
- [Przygotowanie dostępu czterech osób](infra/vps/README.md)
- [CI, ochrona main i wdrożenie aplikacji](infra/deploy/README.md)
- [Podział pracy i pierwsze zadania](docs/TASKS.md)

## Konfiguracja integracji

WEBFLEET jest odczytywany wyłącznie przez backend. Dane pobiera z lokalnego
`.env`; do Git trafia tylko bezpieczny `.env.example`. Pierwszy przyrost
synchronizuje pojazdy i ostatnie pomiary; historia pozostaje kolejnym zadaniem.
SMTP ma diagnostykę logowania bez wysyłki. Reset e-mail jest w SCRUM-44;
wymaga osobistego adresu przypisanego do konta oraz działającego SMTP. Zdalne uruchomienie wymaga HTTPS oraz
`COOKIE_SECURE=true` w zadaniu infrastruktury.

- [Uruchomienie i testy integracji](backend/README.md)
- [Mapowanie WEBFLEET i dalsze sprawdzenia](docs/WEBFLEET_INTEGRATION.md)

## Inwentarz danych

[SCRUM-112: dane, przepływy i rejestr decyzji](docs/privacy/SCRUM-112-inventory.md)
opisuje datowane snapshoty kodu i rejestr decyzji.
[SCRUM-113: krótkie zasady projektu](docs/privacy/SCRUM-113-project-rules.md)
zbiera cel, dostęp, zasady materiałów i plan zakończenia. Pozostałe decyzje
i konsultacje śledzi [SCRUM-198](https://fleet-flow.atlassian.net/browse/SCRUM-198);
zamknięcie SCRUM-113 nie zatwierdza aktywacji procedur SCRUM-109–111.

## Karty paliwowe

Widok **Karty paliwowe** prowadzi ręczny rejestr z przypisaniami do pojazdów,
historią, statusem, archiwum i opcjonalną ważnością (SCRUM-43). Dostępne są
prywatne układy lista/kafelki dla komputera i telefonu. Rejestr zapisuje tylko
końcówki numerów; PIN jest osobno szyfrowany i dostępny administratorowi
na jawną prośbę. Wymaga zewnętrznego klucza, konfigurowanego w SCRUM-194.
Importy i analityka paliwa pozostają zadaniami SCRUM-74/75/76.
Zakres i testy: [SCRUM-193](docs/qa/SCRUM-193.md),
[API i klucze PIN](docs/qa/SCRUM-192.md).
