# Retrospektywa Sprintu 3

**12 grudnia 2026** · Jakub Czaja, Dawid Hnat, Jakub Nazarewicz i Marcel Głowacki

W Sprincie 3 ukończyliśmy 11 historyjek za **68 SP**. Na przeglądzie 12 grudnia
PO przyjął działanie karty kierowcy i wylogowania drugiej sesji z profilu.
Poprawę wyglądu wydzieliliśmy do osobnej pracy.
[Demonstracja SCRUM-42 i SCRUM-49](https://fleet-flow.atlassian.net/browse/SCRUM-178).

PO potwierdził datę i pełny skład retrospektywy. Poniższe wnioski odtworzono
po spotkaniu z pomiarów, wyników odbioru i decyzji zapisanych w Jirze.

## Jak zakończyły się działania ze Sprintu 2

| Działanie z [retro S2](sprint-2.md) | Właściciel | Wynik |
| --- | --- | --- |
| Codziennie sprawdzać kolejkę PR-ów i przypominać recenzentom | Jakub Czaja | W obu pomiarach żaden PR nie czekał na pierwszą odpowiedź dłużej niż 24 h w dniach dostępności. Pomiary pokazują stan kolejki w dwóch terminach. Nie potwierdzają regularności codziennych przypomnień. |
| Dokończyć pakiet S2 i rozpocząć S3 | Jakub Czaja | **Zakończone.** 20.11 zespół przygotował [materiały 3.2 i 4.2](https://fleet-flow.atlassian.net/browse/SCRUM-143?focusedCommentId=10400), [zamknął S2 i uruchomił S3](https://fleet-flow.atlassian.net/browse/SCRUM-142?focusedCommentId=10399). |
| Doprowadzić jedną historyjkę do pełnego odbioru i powtórzyć pomiar kolejki | Jakub Czaja | **[SCRUM-128](https://fleet-flow.atlassian.net/browse/SCRUM-128) ukończone.** 08.12 zespół [rozliczył sześć kryteriów SCRUM-48](https://fleet-flow.atlassian.net/browse/SCRUM-48?focusedCommentId=10827). 09.12 PO [przyjął zbiorczy raport QA](https://fleet-flow.atlassian.net/browse/SCRUM-152?focusedCommentId=10851) z odnotowanymi brakami w protokole. |
| Ograniczyć rozmiar kodu pobieranego przy otwarciu mapy | Jakub Nazarewicz | **[SCRUM-129](https://fleet-flow.atlassian.net/browse/SCRUM-129?focusedCommentId=10540) ukończone.** W [PR #159](https://github.com/DawidHnat/Projekt_Zespolowy/pull/159) transfer JS spadł z 536 319 do 374 929 B (o 30,1%). Mediana czasu do wyświetlenia obszaru mapy spadła o 29,6% na komputerze i 26,5% na telefonie. Pomiar obejmował po pięć prób bez pobierania kafli Mapbox. |

### Co pokazały pomiary kolejki

| Pomiar (CET) | Otwarte PR-y | Gotowe do review | Bez pierwszej odpowiedzi | Powyżej 24 h |
| --- | ---: | ---: | ---: | ---: |
| [21.11, 22:50](../evidence/SCRUM-128-2026-11-28.md) | 25 | 13 | 3 | 0 |
| [29.11, 08:03](../evidence/SCRUM-128-2026-11-29.json) | 16 | 11 | 2 | 0 |

Kolejka zmalała o dziewięć PR-ów. Wśród PR-ów gotowych do review odsetek bez
odpowiedzi spadł z 3/13 (23%) do 2/11 (18%). Oba pozostałe PR-y mieściły się
w limicie. W S4 warto nadal sprawdzać najpierw PR-y bez odpowiedzi
i przypominać przypisanym recenzentom, zanim miną 24 godziny.

**Odbiór całej historyjki.** Na przykładzie SCRUM-48 widać, dlaczego warto
śledzić jedną funkcję aż do odbioru. Po scaleniu panelu kont pozostały
problemy z komunikatami błędów. Usunął je [PR #224](https://github.com/DawidHnat/Projekt_Zespolowy/pull/224).
Przy kolejnej demonstracji warto od początku ustalić, co użytkownik ma móc
zrobić i po czym zespół pozna, że powiązane funkcje działają razem.

## Nowe działanie na Sprint 4

**Jakub Czaja** odpowiada za wybór dwóch powiązanych historyjek, autorów,
recenzentów oraz wspólnego scenariusza testu i demonstracji.
[SCRUM-176](https://fleet-flow.atlassian.net/browse/SCRUM-176?focusedCommentId=10878)
ma status **Gotowe**. PO zatwierdził ustalenia 11.12, po terminie
wyznaczonym na pierwszy dzień S4.

| Historia | Autor | Recenzent |
| --- | --- | --- |
| [SCRUM-69 · terminy OC i badań](https://github.com/DawidHnat/Projekt_Zespolowy/pull/290) | Jakub Nazarewicz | Dawid Hnat |
| [SCRUM-73 · odbiorcy i kolejka e-mail](https://github.com/DawidHnat/Projekt_Zespolowy/pull/239) | Dawid Hnat | Jakub Czaja |

Scenariusz do sprawdzenia w S4 obejmuje trzy kroki.

1. Zbliżający się termin OC lub badania tworzy jeden alert i jedną wiadomość w kolejce dla odbiorcy.
2. Ponowne przeliczenie terminu nie tworzy duplikatów. Przesunięcie terminu poza okno alertu anuluje oczekującą wiadomość.
3. W osobnej próbie aktywny alert powoduje dokładnie jedno doręczenie przez atrapę poczty. Po wdrożeniu zespół zapisuje wersję, środowisko, datę, wykonawcę i wynik próby na serwerze.

SCRUM-176 rozlicza przygotowanie scenariusza. Wynik demonstracji S4 wymaga osobnego zapisu.

## Ankieta bezpieczeństwa psychologicznego

Zebraliśmy cztery anonimowe odpowiedzi bez nazwisk i adresów e-mail.
W formularzu użyliśmy polskich sformułowań [siedmiu pozycji skali Amy Edmondson](https://web.mit.edu/curhan/www/docs/Articles/15341_Readings/Group_Performance/Edmondson%20Psychological%20safety.pdf)
omawianej w *The Fearless Organization*. Ocena 1 oznaczała „zdecydowanie
się nie zgadzam”, a 7 „zdecydowanie się zgadzam”.

| Pozycja | Skrót stwierdzenia | Średnia po przeliczeniu |
| --- | --- | ---: |
| 1 (R) | Obwinianie za pomyłki | 6,75 |
| 2 | Otwarte poruszanie trudnych tematów | 6,50 |
| 3 (R) | Wykluczanie z powodu odmienności | 7,00 |
| 4 | Poczucie bezpieczeństwa przy podejmowaniu ryzyka | 5,00 |
| 5 (R) | Trudność proszenia o pomoc | 6,75 |
| 6 | Zaufanie, że inni nie będą celowo utrudniać pracy | 6,75 |
| 7 | Docenianie i wykorzystywanie indywidualnych umiejętności | 6,25 |
| | **Średnia całości** | **6,43** |

W pozycjach 1, 3 i 5 odwróciliśmy oceny według wzoru `8 − ocena`.
Wyższa wartość w każdym wierszu oznacza większe poczucie bezpieczeństwa.
Średnią ogólną policzyliśmy z siedmiu niezaokrąglonych średnich.
Wyniki zaokrągliliśmy do dwóch miejsc dopiero przy zapisie.

Najniższą średnią uzyskało poczucie bezpieczeństwa przy podejmowaniu ryzyka
(5,00). Na kolejnej retrospektywie warto zapytać, co ułatwiłoby zgłaszanie
niepewności i proponowanie nowych rozwiązań.

## Prędkość Sprintów 1–3

Liczymy punkty historyjek przypisanych w Jirze do danego sprintu, które
osiągnęły status Gotowe między jego startem a faktycznym zamknięciem.
Pominięto zadania i podzadania. Liczby w nawiasach oznaczają SP.

| Sprint | Ukończone historyjki | Prędkość |
| --- | --- | ---: |
| S1 | SCRUM-5 (8), SCRUM-15 (8), SCRUM-16 (5), SCRUM-83 (3) | **24 SP** |
| S2 | SCRUM-91 (5) | **5 SP** |
| S3 | SCRUM-6 (8), SCRUM-42 (8), SCRUM-48 (8), SCRUM-49 (5), SCRUM-57 (8), SCRUM-62 (5), SCRUM-68 (8), SCRUM-70 (5), SCRUM-85 (5), SCRUM-87 (5), SCRUM-88 (3) | **68 SP** |

[Jira](https://fleet-flow.atlassian.net/jira/software/projects/SCRUM/boards/1)
wskazuje zamknięcie S3 09.12.2026 o 09:09 CET. Wszystkie 11 historyjek ukończono
po planowanym końcu 27.11. Dłuższy czas trwania S3 trzeba uwzględnić przy
porównywaniu prędkości. W JQL można użyć `project = SCRUM AND issuetype = Story`
i kolejno `AND sprint = 1`, `AND sprint = 3` oraz `AND sprint = 4`.

## Sprint 4 i uzasadnienie zakresu

**FF Sprint 4 - moduły i alerty** (ID 36) jest aktywny od 09.12.2026,
09:09 CET. Poniżej cel z Jiry.

> Dostarczyć analitykę i alerty, serwis/koszty, centrum terminów/e-mail, ręczną ewidencję i kolejność tras, słowniki, rejestr kart/wzory importu oraz wyszukiwanie. Równolegle usprawnienia CD/workera i zatwierdzone procedury prywatności. Rejestr kart i wzory muszą poprzedzić import, rozbudowa ewidencji zamknięcie miesiąca. Retencja/eksport/usuwanie wymagają zatwierdzeń z SCRUM-94, bez zgadywania polityki ani aktywacji operacji bez odbioru. Założenie PO: 10–15 h/osobę/tydzień, z review i QA; dostępność i pozostały wysiłek potwierdzają wykonawcy. SP są istniejącą wyceną pełnego zakresu, nie pozostałymi godzinami. Nie sumować punktów rodzica i podzadań.

**Dlaczego zostawiliśmy 74 SP przy najwyższej prędkości 68 SP?**
W zakresie S4 na 14.12 znajduje się 11 historyjek za 71 SP oraz zadanie
[SCRUM-74](https://fleet-flow.atlassian.net/browse/SCRUM-74) za 3 SP.
To o 6 SP więcej od najwyższej prędkości. Dwie z tych historyjek miały już
status Gotowe przed startem S4.

| Historia przypisana do S4 | Data ukończenia | SP |
| --- | --- | ---: |
| [SCRUM-7 · reguła dziennego dystansu i lista alertów](https://fleet-flow.atlassian.net/browse/SCRUM-7) | 02.12 | 8 |
| [SCRUM-61 · porównanie wykorzystania pojazdów](https://fleet-flow.atlassian.net/browse/SCRUM-61) | 08.12 | 5 |

Zostawiliśmy pełny zakres w Jirze, ponieważ do wykonania na starcie pozostawało
**74 − 13 = 61 SP** wycenionej pracy. To o 7 SP mniej niż wynik S3.
Tych 13 SP nie doliczamy ponownie do prędkości. Zadania bez estymaty
oraz czas na review i QA nadal wymagają uwzględnienia przy podziale pracy.
[Zakres w Jirze](https://fleet-flow.atlassian.net/issues/?jql=project%20%3D%20SCRUM%20AND%20sprint%20%3D%2036).
