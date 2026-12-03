# Retrospektywa Sprintu 3

Aktualizacja 30.11: [pakiet domknięcia pięciu kart Jakuba i prompty
zespołu](../evidence/SCRUM-S3-closeout-2026-11-30.md). Wymóg osobnego
ręcznego QA każdej implementacji zastępuje jedno zbiorcze QA sprintu
w SCRUM-152. Rozliczenie pełnego zakresu Story i rzeczywiste omówienie
wyników przez zespół nadal pozostają odrębnymi wynikami; nie wpisano spotkania.

**Stan przygotowania 29.11.2026.** PO potwierdził 28.11 w czacie, że Review i retro
jeszcze się nie odbyły. Nie ma podpisanego protokołu, uczestników, wniosków
ani wyników ankiety. Uzupełniamy je dopiero po rzeczywistym spotkaniu.
[SCRUM-175](https://fleet-flow.atlassian.net/browse/SCRUM-175) pozostaje Gotowe
jako dostarczony pakiet przygotowawczy; nie potwierdza to wykonania spotkania.

Odczyt Codex na polecenie Jakuba Czai z 28.11: main i publiczny SHA `13a40c3`,
readiness HTTP 200. [CI/deploy/smoke](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644)
PASS; niezależny ręczny SCRUM-152 nadal BLOCKED. [Bieżące dowody i otwarty zakres](../SPRINT_3_REVIEW.md).

## Działania z retrospektywy Sprintu 2

| Działanie | Stan odczytany 27.11.2026 |
| --- | --- |
| Jakub Czaja codziennie sprawdza kolejkę PR-ów i przypomina reviewerom | W toku. SCRUM-128 zawiera pierwszą migawkę z 21.11. Próbny odczyt 27.11 o 16:48:27 dał 39 otwartych, 29 gotowych do review, 0 bez odpowiedzi i 0 ponad 24 h. Start 21.11 dał odpowiednio 25, 13, 3 i 0. Odczyt po siedmiu dniach przypada 28.11, po 22:50:22 CET. [SCRUM-128](https://fleet-flow.atlassian.net/browse/SCRUM-128) |
| Dokończyć pakiet S2 i uruchomić istniejący Sprint 3 | Działanie zakończone. Jira wskazuje zamknięcie S2 i start S3 20.11.2026. [SCRUM-142](https://fleet-flow.atlassian.net/browse/SCRUM-142) · [SCRUM-143](https://fleet-flow.atlassian.net/browse/SCRUM-143) |
| Doprowadzić jedną Story S3 do pełnego DoD i powtórzyć pomiar kolejki | W toku. Na dzień odczytu żadna Story S3 nie jest w kategorii Gotowe. [SCRUM-128](https://fleet-flow.atlassian.net/browse/SCRUM-128) |
| Poprawić rozmiar bundla mapy i zmierzyć efekt | Cel ustalono na odroczone ładowanie i mniejszy transfer. Odbiór pomiaru i niezależne review końcowej wersji pozostają otwarte. [SCRUM-129](https://fleet-flow.atlassian.net/browse/SCRUM-129) · [PR #159](https://github.com/DawidHnat/Projekt_Zespolowy/pull/159) |

Aktualizacja 28.11: SCRUM-129 jest **Gotowe** od 27.11 o 21:32:11 CET;
powyższy wiersz opisuje wcześniejszy stan. SCRUM-128 nadal wymaga pełnego DoD
wybranej SCRUM-48 i omówienia wyników przez zespół. [Pełna tabela DoD i pomiar](../evidence/SCRUM-128-2026-11-28.md).

| Odczyt (CET) | Otwarte | Gotowe do review | Bez pierwszej odpowiedzi | Ponad 24 h w dniach dostępności |
| --- | ---: | ---: | ---: | ---: |
| 21.11, 22:50:22 — pierwszy | 25 | 13 | 3 | 0 |
| 28.11, 18:45:22 — faktyczny wcześniejszy odczyt | 15 | 11 | 2 (#205, #208) | 0 |
| 29.11, 08:03:03 — rzeczywisty pomiar po siedmiu dniach | 16 | 11 | 2 (#205, #208) | 0 |

Drugi wiersz wykonano po 163,9169 h; nie przypisujemy mu planowanej godziny
22:50 ani pełnych 168 h. Wyłączenia i definicja odpowiedzi pozostają zgodne
z pierwszym pomiarem. [Migawka z SHA i linkami odpowiedzi](../evidence/SCRUM-128-2026-11-28.json).
Różnica wcześniejszych odczytów: −10 otwartych, −2 gotowe, −1 bez odpowiedzi,
bez zmiany liczby ponad 24 h. Nie zastępuje to dyskusji zespołu ani review
aktualnych rewizji. Pomiar po siedmiu dniach wykonano **29.11 o 08:03:03 CET**,
po 177,2115 h, czyli później niż planowane 28.11, 22:50:22. [Druga migawka](../evidence/SCRUM-128-2026-11-29.json).
Nie dopisujemy wyniku pod planowaną godziną. Wynik względem pierwszego odczytu:
−9 otwartych, −2 gotowe, −1 bez odpowiedzi, 0 zmiany ponad 24 h.
Czaja zapisuje omówienie zespołu; pełny DoD Story nadal pozostaje otwarty.

[Zapis ustaleń retrospektywy S2](sprint-2.md).

## Proponowane nowe działanie

Na Planningu Sprintu 4 wybrać dwie powiązane Story do demonstracji.
Najpóźniej po pierwszym dniu sprintu w Jirze zapisać dwóch rzeczywistych
autorów, drogę review, wspólny scenariusz CI i warunki sprawdzenia na serwerze.
Właścicielem propozycji jest **Jakub Czaja**. Zespół rozstrzyga na retrospektywie,
czy przyjmuje to działanie. [SCRUM-176](https://fleet-flow.atlassian.net/browse/SCRUM-176).

## Ankieta bezpieczeństwa psychologicznego

Każdy członek zespołu wypełnia ankietę bez nazwiska w skali od 1 do 7.
Ocena 1 oznacza, że stwierdzenie zupełnie nie opisuje zespołu, a 7, że
opisuje go bardzo trafnie. W tabeli są skrócone etykiety siedmiu pozycji Amy
Edmondson. [Źródło skali i pełne sformułowania](https://web.mit.edu/curhan/www/docs/Articles/15341_Readings/Group_Performance/Edmondson%20Psychological%20safety.pdf).

| Pozycja | Skrócona etykieta | Średnia po przeliczeniu |
| --- | --- | ---: |
| 1 (R) | Wypominanie błędów | — |
| 2 | Poruszanie problemów i trudnych tematów | — |
| 3 (R) | Odrzucanie osób z powodu odmienności | — |
| 4 | Swoboda podejmowania ryzyka | — |
| 5 (R) | Trudność proszenia o pomoc | — |
| 6 | Brak celowego utrudniania pracy innym | — |
| 7 | Docenianie i wykorzystywanie indywidualnych umiejętności | — |
| | **Średnia całości** | **—** |

Dla każdej odpowiedzi z pozycji 1, 3 i 5 liczymy `8 − ocena`. Następnie
liczymy średnią dla każdej pozycji i średnią z siedmiu średnich przed
zaokrągleniem. Do repozytorium wpisujemy wyłącznie osiem zagregowanych liczb.

## Prędkość i Sprint 4

Prędkość to suma istniejących estymat Story ukończonych w sprincie.
Dla zamkniętych sprintów granicą jest faktyczny czas zamknięcia Jira.
Dla aktywnego Sprintu 3 wynik jest odczytem wstępnym.

| Sprint | Ukończone Story | Prędkość |
| --- | --- | ---: |
| 1 | SCRUM-5 (8), SCRUM-15 (8), SCRUM-16 (5), SCRUM-83 (3) | 24 SP |
| 2 | SCRUM-91 (5) | 5 SP |
| 3 | Odczyt z 29.11.2026 · 27 zgłoszeń: 8 Gotowe, 10 W toku, 9 W trakcie weryfikacji. 11 Story o łącznej estymacie 68 SP, żadna Story w kategorii Gotowe | 0 SP wstępnie |

Odczyt można powtórzyć w Jira dla `project = SCRUM AND issuetype = Story`
z warunkiem `sprint = 1`, `sprint = 3` i `sprint = 4`. Daty statusu Gotowe
należy porównać z datą zamknięcia odpowiedniego sprintu.

Odczyt 28.11 potwierdza 24 SP Story S1 zamkniętych przed 09.11, 16:10:44 CET
oraz 5 SP SCRUM-91 zamkniętej 19.11, 07:36:27 CET, przed faktycznym zamknięciem
S2 20.11, 07:15:25 CET. Planowany koniec sprintu nie jest datą jego zamknięcia.
S3 pozostaje aktywny, więc końcowe SP są BLOCKED do rzeczywistego zamknięcia.
Nie sumujemy SP zadań pomocniczych i Story ani punktów rodzica i dzieci.

Jira pokazuje **FF Sprint 4 - moduły i alerty** (ID 36) jako przyszły sprint.
Obecny cel obejmuje analitykę i alerty, serwis i koszty, ewidencję, karty
paliwowe, wyszukiwanie oraz usprawnienia CD i prywatności. Razem w
sprincie jest **74 SP**, w tym 71 SP Story oraz 3 SP zadania SCRUM-74.
[Tablica Jira](https://fleet-flow.atlassian.net/jira/software/projects/SCRUM/boards/1).

Przy dotychczasowej najwyższej prędkości 24 SP robocza propozycja dla
Planningu to **21 SP**: SCRUM-7 (8), SCRUM-61 (5) i SCRUM-69 (8).
Proponowany cel to przejście od porównania wykorzystania pojazdu do odczytu
i obsługi jego alertu. Ostateczny zakres, cel, start i ewentualne uzasadnienie
przekroczenia wynikają z decyzji zespołu 28.11.

To wcześniejsza propozycja do rozmowy, nie uzgodnione zobowiązanie.
Na 28.11 Sprint 4 (ID 36) pozostaje przyszły; nie zmieniono jego celu, zakresu,
dat ani przypisań. PO i zespół po spotkaniach potwierdzają rzeczywistą
dostępność, pojemność, cel i decyzje o otwartych pozycjach S3.

### Ustalenia do zapisania po spotkaniu

| Pole | Dowód |
| --- | --- |
| Wynik działań z retro S2 | Faktyczne wnioski zespołu i pomiar kolejki z 28.11 |
| Nowe działania | Treść, właściciel, termin i mierzalne sprawdzenie |
| Zamknięcie S3 | Czas zamknięcia Jira, ukończone Story, końcowe SP i linki QA |
| Decyzja S4 | Uzgodniony cel, zakres, SP, pojemność oraz decyzja o przenoszonych pracach |

Pomiar po siedmiu dniach jest już dostarczony; jego omówienie oraz pozostałe
ustalenia w czterech wierszach pozostają otwarte do faktycznych spotkań.
Wynik ankiety zapisujemy najwyżej jako agregaty; każdy oddaje swój wkład
we własnym imieniu. SCRUM-176 pozostaje propozycją działania do przyjęcia
przez zespół, z parą funkcji i autorami wskazanymi na Planningu S4.

Odbiory na urządzeniach i decyzję o pull-to-refresh PO przełożył do
Sprintu 4. Wcześniej przejdź zależności kont, historii i kartoteki,
ustal środowisko QA i dobierz zakres do rzeczywistej pojemności zespołu.
