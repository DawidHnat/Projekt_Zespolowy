# SCRUM-113 — zasady korzystania z danych w projekcie Fleet-Flow

Wersja 1, **04.12.2026**. Właściciel dokumentu: **Jakub Czaja (PO)**.
Zakres projektu i plan zakończenia potwierdzone przez PO; przegląd techniczny
przez Dawida Hnata pozostaje do wykonania w PR. Dokument opisuje ustalenia
projektowe; nie potwierdza wykonania usunięcia ani konsultacji.

## Cel i dane

Fleet-Flow jest projektem zespołowym korzystającym z rzeczywistych danych
**jednej firmy i jednego API WEBFLEET**, bez rozszerzenia na inne firmy.
Obejmuje dane pojazdów, pozycji GPS, przejazdów, ręcznie wprowadzanych kierowców
i przypisań oraz konta użytkowników i pliki projektu. Dane mają służyć wyłącznie
realizacji projektu. Szczegóły kategorii i magazynów zawiera
[inwentarz](SCRUM-112-inventory.md), którego datowane snapshoty są historyczne.
Według relacji Jakuba właściciel udzielił ustnej zgody 02.10.2026;
tożsamość firmy i właściciela pozostaje w prywatnym rejestrze, poza Git/Jira.

## Dostęp i prezentacja

Dostęp zespołu obejmuje **Jakuba Czaję, Dawida Hnata, Jakuba Nazarewicza
i Marcela Głowackiego**, przez własne konta i dostępne uprawnienia aplikacji.
PO potwierdził możliwość pokazu prowadzącemu. Nie ustalono zgody na publiczne
udostępnianie rzeczywistych danych. Dane identyfikujące firmę, osoby, trasy,
adresy i sekrety nie trafiają do publicznego repozytorium ani materiałów.
Ten zapis nie rozszerza uprawnień użytkowników w aplikacji.

## Testy i materiały

Testy automatyczne, CI, prompty dla agentów i publiczne materiały używają
danych syntetycznych. Zrzuty do publicznych zgłoszeń i prezentacji publicznych
muszą być przygotowane bez danych rzeczywistych i sekretów.
Pokaz prowadzącemu odbywa się w uzgodnionym zakresie; nie oznacza publikacji
danych. Testowanie przez agenta nie wymaga odczytywania danych klienta ani
uruchamiania żywego API lub SMTP. QA nowych funkcji pozostaje zbiorcze
w [SCRUM-152](https://fleet-flow.atlassian.net/browse/SCRUM-152).

## Zakończenie i odpowiedzialność

Korzystanie z danych projektu kończy się **28.02.2027**. Projekt nie będzie
kontynuowany. Po tym terminie dane zgromadzone dla projektu mają zostać usunięte:

| Osoba | Zadanie |
| --- | --- |
| Jakub Czaja | Koordynuje zakończenie i zbiera potwierdzenia wykonania oraz informacje o pozostałych kopiach. |
| Dawid Hnat | Przygotowuje usunięcie z VPS i kopii projektu, z rozpoznaniem zakresu, dostępu i sposobu potwierdzenia. |
| Każdy członek zespołu | Usuwa własne lokalne eksporty i kopie danych projektu oraz przekazuje potwierdzenie Jakubowi. |

To **potwierdzony plan, nie wykonana operacja**. Szczegóły bezpiecznego wykonania,
obsługi kopii i ewentualnych wyjątków rozlicza
[SCRUM-198](https://fleet-flow.atlassian.net/browse/SCRUM-198) przed aktywacją
procedur. Ten PR nie uruchamia usuwania ani nie zmienia konfiguracji serwera.

## Pozostałe decyzje i domknięcie zadania

SCRUM-113 dostarcza tę krótką kartę zasad. Po przeglądzie technicznym Dawida,
wymaganym CI i scaleniu PR do `main` jego zakres jest kompletny. Osobny odbiór
QA ani konsultacja DPIA nie są warunkiem tego przyrostu dokumentacji.

Pozostałe decyzje P01–P18, szczegółowe procedury, konsultacje i screening
przechodzą do **SCRUM-198 poza S3**; dotychczasowe braki pozostają jawne.
Nie przeprowadzono konsultacji i nie przedstawiono wyniku screeningu.
Zamknięcie SCRUM-113 nie zatwierdza całej polityki, 365 dni retencji logów ani
aktywacji mechanizmów SCRUM-109/110/111. Pełny backup/restore ma osobny zakres
SCRUM-84/S5. Historia: [arkusz ustaleń](SCRUM-113-decision-sheet.md).

Źródła: relacja PO w
[komentarzu 10362](https://fleet-flow.atlassian.net/browse/SCRUM-113?focusedCommentId=10362),
odroczenie w
[10521](https://fleet-flow.atlassian.net/browse/SCRUM-113?focusedCommentId=10521)
i [10574](https://fleet-flow.atlassian.net/browse/SCRUM-113?focusedCommentId=10574),
oraz decyzja PO w rozmowie z 04.12.2026 o uproszczeniu zakresu i potwierdzeniu
daty oraz odpowiedzialności za zakończenie projektu.
