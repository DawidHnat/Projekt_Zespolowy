# Przegląd Sprintu 3 · stan dowodów 29.11.2026

**Aktualizacja08.12.2026:** [wydanie po kroku04, aktualna mapa48, jawne odroczenia i oba istniejące pomiary](evidence/S3-step04-scope-2026-12-08.md). Starsze sekcje poniżej zachowują datowany stan historyczny; demo/omówienie dopiero06.

**Aktualizacja 30.11.2026:** [pięć otwartych kart Jakuba, mapa AC profilu
i gotowe prompty zespołu](evidence/SCRUM-S3-closeout-2026-11-30.md).
Ręczne QA decyzją PO jest zbiorcze w SCRUM-152; nie wymagamy osobnego
podpisu QA każdej implementacji. Starsze stany w tabelach pozostają
datowanym zapisem. Dla SCRUM-178 [potwierdzono dwóch rzeczywistych
autorów na main](evidence/SCRUM-178-authorship-2026-11-30.md);
rzeczywiste demo i omówienie SCRUM-128 nadal oczekują spotkania.

[Sprint 3 w Jirze](https://fleet-flow.atlassian.net/jira/software/projects/SCRUM/boards/1)
rozpoczęto 20.11.2026 o 07:15:30.480 CET; planowany koniec to
27.11.2026 o 23:59:59.999 CET. Sprint nadal jest aktywny.
**PO potwierdził 28.11 w czacie: Review i retro jeszcze się nie odbyły.**
Ten dokument jest pakietem dowodów, bez podpisu spotkania, demo i akceptacji QA.

Aktualizacja 29.11: Jira nadal ma aktywny S3, przyszły S4 i te same otwarte
odbiory; nie znaleziono późniejszego protokołu spotkań ani QA. Pomiar kolejki
po siedmiu dniach wykonano faktycznie **29.11 o 08:03:03 CET**, po 177,2115 h:
16 otwartych, 11 gotowych, 2 bez odpowiedzi, 0 ponad 24 h. [Migawka](evidence/SCRUM-128-2026-11-29.json).
Publiczny odczyt SHA/readiness z 28.11 pozostaje ostatnim zaliczonym odczytem
agenta; ponowienie 29.11 było BLOCKED przez reset połączenia. Nie oznacza to
potwierdzonej awarii aplikacji. Main nadal wskazuje `13a40c3` w API GitHub.

## Aktualny stan i następny krok

Odczyt: Codex na polecenie Jakuba Czai, 28.11.2026. Main to
`13a40c3b31120b39fe3757a35de114f4a0863b32`. Publiczne
[status.html](https://fleet-flow.pl/status.html) wskazuje `13a40c3`, a
`/api/health/ready` zwraca HTTP 200 i `status=ok`. To odczyt bez logowania.
[CI, deploy i oba profile Chromium](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644)
są zaliczone. Konkretny dowód wspólnego scenariusza to
[Post-deploy smoke, krok 5: Verify SCRUM-42 and SCRUM-49 on the development server](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644/job/141042670754#step:5:1).
Wykonawcą był runner Actions na deweloperskim HTTPS, w jednej sesji viewer.
Odczyt istniejącego wyniku przez agenta nie stanowi ręcznego QA Marcela.

Najbliżej: Dawid wykonuje niezależny review #208 po aktualizacji do main i
sprawdzeniu nowego CI. Następnie uzgadnia zwykły merge/deploy, kontrolowane
przełączenie SMTP z kopią konfiguracji i możliwością powrotu oraz readiness/smoke.
Marcel odbiera konta i profil na wskazanej wspólnej wersji. Kolejność przekazano
do potwierdzenia Dawidowi; nie jest to deklaracja wykonania wdrożenia SMTP.

| Przyrost do odebrania | Dowód / rzeczywisty stan | Właściciel i warunek powrotu |
| --- | --- | --- |
| SCRUM-182 / [#208](https://github.com/DawidHnat/Projekt_Zespolowy/pull/208) | Head `24c534996d90ba829a0e10427f1196dc8bf37c12`, baza main `13a40c3`. [Aktualne CI po retestach](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46172315416/attempts/2) PASS, w tym Required CI. Desktop: 97 PASS / 0 FAIL / 2 dozwolone SKIP, syntetyczna mapa 2/2. [Pierwszy run](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46172315416/attempts/1) pozostaje FAIL testu odtworzenia akcentu; przyczyny nie ustalono. Brak niezależnego review. | Czaja: kod; Dawid: aktualny review i uzgodnienie operacji. BLOCKED do review oraz odbioru przełączenia i powrotu. |
| SCRUM-48 → SCRUM-49 / #161, #162 | #162 scalono do #161, a #161 do main w `e19a713`; kod potwierdzania adresu jest w drzewie `13a40c3`. Dawid zatwierdził końcowe `97973e2`. Brak scalenia nie jest już blokadą. | Marcel: pełne AC na wspólnym wydaniu; PO: odbiór zakresu. BLOCKED do QA i SMTP. [Poprawiony opis blokady](https://fleet-flow.atlassian.net/browse/SCRUM-49?focusedCommentId=10414). |
| SCRUM-180 / [#205](https://github.com/DawidHnat/Projekt_Zespolowy/pull/205) | `14c4185`, baza `13a40c3`, [CI PASS](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46166039389). 4:18 zamiast 6:08, ale 23,27 zamiast 19,25 min runnerów; pojedyncze przebiegi. | Czaja przypisany, W trakcie weryfikacji. Dawid: aktualny review i dowód ochrony main. Poza 27 kartami S3. |
| Historia / [#191](https://github.com/DawidHnat/Projekt_Zespolowy/pull/191) | `452642d5`, CI PASS, ale statyczny FAIL: `reconcile_day` fizycznie usuwa nieopisane przejazdy i brakujące postoje wbrew [soft-withdrawal](https://github.com/DawidHnat/Projekt_Zespolowy/pull/191#issuecomment-7225106648). [Request changes](https://github.com/DawidHnat/Projekt_Zespolowy/pull/191#pullrequestreview-6099414034). | Nazarewicz poprawka, Dawid kontrakt/review; wymagany test dwóch kompletnych raportów, ponowienia i powrotu obu rodzajów rekordów na izolowanym PostgreSQL. |
| Ewidencja / [#202](https://github.com/DawidHnat/Projekt_Zespolowy/pull/202) | `ab1c7626`, CI PASS; przegląd statyczny potwierdza zakres klawiatury, okresu, 503/retry i axe. Odpowiedź API jest atrapą; brak dowodu soft-withdrawal. Brak bieżącego Approved. | Marcel i Dawid: aktualizacja bazy, kontraktu i retesty po #191. [Decyzja metryk SCRUM-62](https://fleet-flow.atlassian.net/browse/SCRUM-62?focusedCommentId=10573): wycofane poza sumą znanych km i liczbą bez celu, rekordy/adnotacje zachowane. Dawid potwierdza kontrakt przed testami. |
| Kartoteka / [#204](https://github.com/DawidHnat/Projekt_Zespolowy/pull/204) | `8f1ec543`, baza `13a40c3`, [CI PASS](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165798657), Approved Czai na bieżącym SHA. GraphQL nadal REVIEW_REQUIRED. | Nazarewicz + Dawid: osobna decyzja drogi całego stosu, 67 plików i zakres archiwizacji/ręcznych aut/dokumentów/kategorii; opis pozostaje szablonem. Poprawność rewizji nie zamyka zakresu, duplikacji ani reguł review. |
| SCRUM-70 | Macierz w stosie #204 nadal `pending-po`. | Dawid + PO: [przypadek / oczekiwane zachowanie / kto zatwierdza](https://fleet-flow.atlassian.net/browse/SCRUM-70?focusedCommentId=10575), zwłaszcza długość/miejsca D1, przyczepa, override i dane historyczne. |
| SCRUM-149 / [#203](https://github.com/DawidHnat/Projekt_Zespolowy/pull/203) | `73fd6191`, [CI FAIL](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46164370389/job/141038547528): npm test 73 PASS / 1 FAIL; brak jawnej polityki scroll dla `.account-dialog` i `.usage-table-wrap`. | Nazarewicz naprawa, Dawid review. Czaja odbiera urządzenia i rozstrzyga pull-to-refresh w S4 według [10527](https://fleet-flow.atlassian.net/browse/SCRUM-149?focusedCommentId=10527); Chromium nie odbiera Safari/iOS ani gestów. |
| SCRUM-120 / [#207](https://github.com/DawidHnat/Projekt_Zespolowy/pull/207) | `49c4c63`, draft. PO przekazał decyzję podziału agentowi; wydzielono [SCRUM-183](https://fleet-flow.atlassian.net/browse/SCRUM-183) poza sprintem. | Marcel: osobny klucz w gałęzi i opis zakresu dokumentacji, aktualizacja main/CI; Dawid review. SCRUM-120 i polityki pozostają otwarte. |

Cztery rzeczywiste wiadomości wysłano z lokalnej FastAPI i odebrano w SPAM.
PO potwierdził 28.11 w czacie, że dostawa jest akceptowana, a SPAM nie blokuje
odbioru tego zakresu. Ten element odhaczono; nie jest to wynik VPS, Inbox ani
ręcznego QA. Nowa wysyłka wymaga osobnego polecenia PO i potwierdzenia skrzynki.
Wygląd i stopkę PO wykona później w osobnym
[SCRUM-184](https://fleet-flow.atlassian.net/browse/SCRUM-184), przypisanym
Jakubowi Czai w backlogu, bez zmiany sprintu i bez blokowania dostawy.

[Pełna tabela DoD SCRUM-48 i oba faktyczne pomiary kolejki](evidence/SCRUM-128-2026-11-28.md).
Stan Jiry S3 ponownie odczytany 29.11: 27 kart — 8 Gotowe, 10 W toku, 9 W trakcie weryfikacji;
11 Story / 68 SP i 0 SP Story wstępnie. Końcowy wynik ustalamy po rzeczywistym
zamknięciu, według jego czasu i historii statusów, bez sumowania rodziców i dzieci.

## Proponowane demo

Kartoteka i przypisania kierowców [SCRUM-42](https://fleet-flow.atlassian.net/browse/SCRUM-42)
oraz profil i wylogowanie urządzeń [SCRUM-49](https://fleet-flow.atlassian.net/browse/SCRUM-49)
korzystają z tej samej sesji. Na wdrożeniu pokaż widok kierowców i własny
profil na dopuszczonym koncie. W środowisku syntetycznym pokaż kartę kierowcy
z przypisaniem, a następnie z poziomu profilu wyloguj wszystkie urządzenia.
Wspólny test sprawdza, że druga wcześniej aktywna sesja otrzymuje HTTP 401
podczas próby odczytu kartoteki.

Kod [SCRUM-178](https://fleet-flow.atlassian.net/browse/SCRUM-178) w [PR #166](https://github.com/DawidHnat/Projekt_Zespolowy/pull/166)
dodał test Playwright z oboma kluczami oraz odczytowy smoke kartoteki
kierowców i własnego profilu w jednej sesji `viewer`. #166 jest na main;
wydzielone konto i sekrety środowiska skonfigurowano, a krok smoke wykonano.
Smoke kończy wyłącznie własną sesję i wypisuje wynik bez treści odpowiedzi.

Na `main` są rzeczywiste wkłady co najmniej dwóch osób z okna Sprintu 3:
[Jakub Czaja, poprawka prywatności wyszukiwania kierowców](https://github.com/DawidHnat/Projekt_Zespolowy/commit/9892f87) i
[Marcel Głowacki, automatyczny test odzyskania mapy](https://github.com/DawidHnat/Projekt_Zespolowy/commit/1e5c51d).
Dla wymaganej pary funkcji **SCRUM-42 + SCRUM-49** podstawowe PR-y #50,
#51 i #31 mają tego samego autora `jczaja51`. #162 również jest jego
autorstwa i trafił do gałęzi #161. Uznanie współautorstwa tej konkretnej
pary wymaga udokumentowanego wkładu drugiego autora z zakresu jednej z
tych Story albo wyboru przez zespół innej, rzeczywiście dostarczonej pary
i wspólnego scenariusza. Poprawka Marcela `91fc665e395b8f3336ac1a5b81788ce53cce7fee`
jest przodkiem main, ale pochodzi z **16.11.2026, 17:30:05 CET**.
Nie zaliczamy jej do wkładu w oknie S3. Inny wkład w tym oknie lub inną parę
potwierdza zespół; agent nie dopisuje cudzych podpisów.

PO 28.11 nie zna dodatkowego wymogu okna autorstwa. Kryteria SCRUM-178 mówią
o dwóch rzeczywistych wkładach na main i demonstracji, bez jawnego ograniczenia
dat wkładu. Nie dokładamy nowego warunku do technicznego odbioru; ewentualny
szczegół kursowy pozostaje do sprawdzenia w źródłowej treści zadania przez PO
i Dawida. Nie znaleziono rozstrzygającego źródła w przejrzanych materiałach
oddania. Brak demo i niezależnego SCRUM-152 nadal blokuje pełny odbiór.

## Blokada

[SCRUM-49](https://fleet-flow.atlassian.net/browse/SCRUM-49) ma flagę
`Impediment` i relację `is blocked by` z
[SCRUM-48](https://fleet-flow.atlassian.net/browse/SCRUM-48).
Komentarz określa, czego brakuje i od kogo.
[Zapis komentarza](https://fleet-flow.atlassian.net/browse/SCRUM-49?focusedCommentId=10414).
Po faktycznym odbiorze i scaleniu zależności odnotuj **Gotowe** w SCRUM-48,
zdejmij flagę w SCRUM-49 i zachowaj link do dowodu w Jirze.

## Historyczny stan przed zjazdem, 27.11.2026

- `main` i publiczna wersja wskazują `17ea095`. Gotowość API HTTP 200,
  wymagane kontrole, deploy i dotychczasowy smoke są potwierdzone.
  [Wersja](https://fleet-flow.pl/status.html) ·
  [CI i deploy](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46011237932) ·
  [Smoke](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46011237932/job/140553505637)
- Kartoteka i podstawowy profil są na `main`. Właściwy odbiór kartoteki oraz
  potwierdzanie zmiany e-maila pozostają otwarte. Wyniki Marcela dla Chromium
  przyjęto jako dowód częściowy. [SCRUM-54](https://fleet-flow.atlassian.net/browse/SCRUM-54?focusedCommentId=10517) · [#31](https://github.com/DawidHnat/Projekt_Zespolowy/pull/31) · [#161](https://github.com/DawidHnat/Projekt_Zespolowy/pull/161)
- PO potwierdził pomocniczą ewidencję z sumą znanych kilometrów i liczbą przejazdów
  bez celu. Import i widok okresu wchodzą po uzgodnieniu grafu migracji i
  kontraktu #191/#192. [SCRUM-62](https://fleet-flow.atlassian.net/browse/SCRUM-62?focusedCommentId=10514)
- W próbie demonstracji #166 zapisz dwa profile CI i odczytowy smoke
  wydzielonego `viewer` po wdrożeniu tej zmiany. Dawid sprawdza gotowość
  środowiska, Marcel zapisuje niezależne QA, prowadzący spotkanie zapisuje
  wynik faktycznego demo. [SCRUM-178](https://fleet-flow.atlassian.net/browse/SCRUM-178) · [SCRUM-152](https://fleet-flow.atlassian.net/browse/SCRUM-152)

## Historyczna propozycja integracji z 27.11

Poniższa tabela zachowuje odczyt 27.11, a nie aktualną instrukcję merge.
Bieżące rozstrzygnięcia są w tabeli na początku dokumentu.
Na wszystkich wskazanych historycznych SHA przeszły `Required CI`,
`Backend (3.13)` i `Lint`. Ponowny przegląd wykazał otwarte poprawki.
Dawid potwierdza [kolejność i graf migracji](https://github.com/DawidHnat/Projekt_Zespolowy/pull/191#issuecomment-7222491233).
Każdy przyrost wraca do review i QA po aktualizacji bazy.

| Kolejność | PR i sprawdzony SHA | Blokada i właściciel |
| --- | --- | --- |
| 1 | [#191](https://github.com/DawidHnat/Projekt_Zespolowy/pull/191) · `df371ae` | Nazarewicz i Dawid. Blokada zapisów podczas downgrade, uzgodnienie wycofanych pozycji ze źródła z zachowaniem adnotacji, konflikt fixture E2E z #161. |
| 2 | [#192](https://github.com/DawidHnat/Projekt_Zespolowy/pull/192) · `a10e638` | Nazarewicz. Zgodność z definicją MVP, anulowane ładowanie w niepoprawnym okresie i konflikt stylów z #191. Marcel odbiera pokrycie i trwałość danych. |
| 3 | [#171](https://github.com/DawidHnat/Projekt_Zespolowy/pull/171) · `2e87bca` | Dawid. Przywrócony pojazd z flagą nieaktywny w źródle musi być dostępny w uzgodnionym widoku. Sprawdzić regresję historii. |
| 4 | [#173](https://github.com/DawidHnat/Projekt_Zespolowy/pull/173) · `3e94d6e` | Dawid. Powiązanie pojazdów musi przenieść przejazdy, postoje i dni pokrycia oraz rozwiązać kolizje kluczy w transakcji. |
| 5 | [#187](https://github.com/DawidHnat/Projekt_Zespolowy/pull/187) · `5b60b66` | Dawid. Trwały magazyn i wspólne odtworzenie bazy i plików, walidacja, skanowanie, limity i obsługa krótkiego zapisu. |
| 6 | [#188](https://github.com/DawidHnat/Projekt_Zespolowy/pull/188) · `c0d2290` | Dawid. Reguła D1 uwzględnia długość i miejsca. Brak danych daje „do sprawdzenia”. Uzgodnić transakcję przypisań i właściciela rewizji pełnej kartoteki. [Decyzja macierzy](https://github.com/DawidHnat/Projekt_Zespolowy/pull/188#issuecomment-7222483093) |
| 7 | [#204](https://github.com/DawidHnat/Projekt_Zespolowy/pull/204) · `096bbc8` | Nazarewicz i Dawid. Wydzielić pełną kartotekę po integracji stosu. Rewizja 0016 występuje także w #188. Przed downgrade zserializować kontrolę z zapisami. |
| Niezależnie | [#168](https://github.com/DawidHnat/Projekt_Zespolowy/pull/168) · `61053bb` | Przyrost przeniesiono do [#206](https://github.com/DawidHnat/Projekt_Zespolowy/pull/206) pod kluczem [SCRUM-181](https://fleet-flow.atlassian.net/browse/SCRUM-181). Dawid przegląda nowy PR. Marcel nadal prowadzi retesty i pełny odbiór SCRUM-120/121. |

## Zapis po Review 28.11

**BLOCKED — spotkanie nie odbyło się według potwierdzenia PO z 28.11.**
Rzeczywistą datę wpisujemy po wykonaniu, nawet jeśli będzie późniejsza.

| Pole | Dowód do zebrania |
| --- | --- |
| Wersja i środowisko | Wdrożony SHA, adres, Actions i wynik readiness |
| Funkcje i wkład | Dwie Story, autorzy, commity na main i wspólny scenariusz |
| Rzeczywisty przebieg | Data, uczestnicy, co pokazano, wynik oraz uwagi |
| Niedostarczone elementy | Właściciele, blokady, decyzje o przeniesieniu i dalszy plan |

SCRUM-44/175/177 są Gotowe; nie otwieramy ich ponownie. #167 dostarczył pakiet,
#165 kontrakt. Gotowy materiał nie potwierdza odbycia spotkania.
W [SCRUM-113/10574](https://fleet-flow.atlassian.net/browse/SCRUM-113?focusedCommentId=10574)
zachowano decyzję PO z 10521 o wyłączeniu dodatkowych zatwierdzeń/konsultacji
z rozliczenia S3; nie zapisano ich jako wykonanych. SCRUM-109/110/111 nadal
zależą od zatwierdzonych zasad. Po Review i retro PO potwierdza z zespołem
datę i zgodę na zamknięcie, przenoszone karty oraz faktyczny cel i pojemność S4.
SCRUM-176 prowadzi wybór pary funkcji na Planningu S4. Sprintów nie zmieniono.

## Polecenia do indywidualnego oddania

Uruchom na zjeździe z katalogu głównego klonu repozytorium zespołu.

```bash
git fetch --prune origin
gh pr list --state merged --search "merged:2026-11-20..2026-11-27" \
  --limit 100 --json number,author,headRefName
run_id=$(gh run list --branch main --workflow CI --limit 1 \
  --json databaseId --jq '.[0].databaseId')
gh run view "$run_id" --log | grep -F "SCRUM-42 + SCRUM-49"
gh run view "$run_id" --json jobs --jq '.jobs[] | "\(.name) \(.conclusion)"'
git show origin/main:.github/workflows/ci.yml | sed -n '/^  smoke:/,$p'
gh pr view 165 --json reviews --jq \
  '[.reviews[] | select(.state == "APPROVED") | .author.login] | unique'
```

Uzupełnij odpowiedź o ID przebiegu, dwa klucze Story, wycięty krok smoke,
blokadę z komentarzem, odnośniki do plików na `main` oraz nazwę, cel i sumę
SP rzeczywiście aktywnego Sprintu 4. Każdy członek zespołu oddaje odpowiedź
we własnym imieniu.

[Raport wkładu](contribution.md) · [Kontrakt zespołu](../TEAM_CONTRACT.md) ·
[Retrospektywa i plan S4](retro/sprint-3.md) · [Przegląd kontraktu #165](https://github.com/DawidHnat/Projekt_Zespolowy/pull/165).
