# SCRUM-178 — rzeczywiste autorstwo i pozostały wynik Review

Weryfikacja: Codex na polecenie Jakuba Czai, **30.11.2026**. Odczyt lokalnego
Git i metadanych GitHub; bez zmian środowiska lub danych aplikacji.
Badany `main`: `13a40c3b31120b39fe3757a35de114f4a0863b32`.

## Dwa faktyczne wkłady na main

| Autor | Commit, data autorska Europe/Warsaw | Rzeczywisty wkład |
| --- | --- | --- |
| Jakub Czaja | [c7e1a77cf2fd3ad7d2e97e1b25e986402b0a5d23](https://github.com/DawidHnat/Projekt_Zespolowy/commit/c7e1a77cf2fd3ad7d2e97e1b25e986402b0a5d23), 23.11.2026 21:19:04 | Wspólny test SCRUM-42/49 i odczytowy smoke profilu/kartoteki w #166 |
| Marcel Głowacki (`mglowacki0`) | [91fc665e395b8f3336ac1a5b81788ce53cce7fee](https://github.com/DawidHnat/Projekt_Zespolowy/commit/91fc665e395b8f3336ac1a5b81788ce53cce7fee), 16.11.2026 17:30:05 | Poprawka wyścigu zegara w `frontend/e2e/profile-sessions.spec.ts`, testach wspólnego mechanizmu sesji |

`git merge-base --is-ancestor COMMIT MAIN` zwrócił **0 dla obu commitów**.
Dodatkowo potwierdzono obecność implementacji profilu Jakuba
`0408144b943bc7ad5e9e3d47ae4f0b5640c94b7e` i merge #166
`27e04ff1a933977607518691d9033b0dd3669d4c` w tym samym main.
Dat nie zmieniono; wkład Marcela z 16.11 nie jest pracą w oknie 20–27.11.
Opis SCRUM-178 wymaga dwóch rzeczywistych wkładów na main, nie wskazuje
tego dodatkowego okna. Jeśli źródłowe wymaganie oddania stanowi inaczej,
PO rozlicza różnicę na podstawie faktycznego źródła, nie fikcyjnego commita.

## Wykonany test i smoke

[PR #166](https://github.com/DawidHnat/Projekt_Zespolowy/pull/166) jest scalony.
W `frontend/e2e/drivers.spec.ts` wspólny przypadek SCRUM-42 + SCRUM-49
odczytuje kartę kierowcy, tworzy drugą niezależną sesję, wykonuje logout-all
z profilu i wymaga 401 oraz braku danych kartoteki w drugiej sesji.

Runner 28.11 na main `13a40c3` zaliczył ten scenariusz na
[desktopie](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644/job/141040686913)
i [mobile](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644/job/141040687023).
[Smoke](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644/job/141042670754)
potwierdził zgodny SHA, HTTPS/readiness i odczyt własnego profilu oraz
kartoteki w jednej sesji viewer; wylogował wyłącznie swoją sesję.
To historyczny dowód runnera, nie nowa próba dwóch sesji na VPS.

## Pozostaje prawdziwa demonstracja

Kod/test i dowód autorstwa są przygotowane. PO potwierdził, że Review/retro
jeszcze się nie odbyły. Nie wpisujemy ich jako wykonanych.

1. Dawid potwierdza rzeczywisty SHA i uzgodnione środowisko demonstracji.
2. Na Review pokazać odczyt kierowcy/przypisania i własnego profilu.
3. Na syntetycznych kontach pokazać dwie sesje, logout-all i odmowę odczytu
   w drugiej. Nie wykonywać operacji zapisu na cudzych lub rzeczywistych kontach.
4. Jakub zapisuje wynik i akceptację; Marcel prowadzi zbiorcze QA w SCRUM-152.

| Wynik do zapisania po demonstracji | Stan na 30.11 |
| --- | --- |
| Faktyczna data i uczestnicy | Oczekuje spotkania |
| Wersja, środowisko i wykonawca | Oczekuje potwierdzenia Dawida |
| Oczekiwane/rzeczywiste zachowanie, PASS/FAIL/BLOCKED i dowód | Oczekuje demonstracji |
| Decyzja PO o pełnym zakresie SCRUM-178 | Oczekuje demonstracji |

Brak odrębnego QA tej implementacji nie jest przeszkodą merge; rzeczywiste
demo pozostaje jawnym kryterium tej karty. Komentarz nie ponawia dawnego
zdarzenia merge. Po dostarczeniu całego wyniku status rozlicza uprawniony
odbiorca; ewentualny końcowy PR z kluczem 178 musi zawierać rzeczywisty wynik.
