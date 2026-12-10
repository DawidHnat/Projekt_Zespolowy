# Pięć kart Jakuba w S3 — pakiet do domknięcia

Stan odczytany **30.11.2026** przez Codex na polecenie Jakuba Czai.
To aktualizacja SCRUM-128, nie podpis odbioru innych osób ani protokół
nieodbytego spotkania. Badany main: `13a40c3b31120b39fe3757a35de114f4a0863b32`.

## Ukończenie implementacji i zbiorcze QA

Decyzja PO: cały zakres implementacji + niezależny review + zielone wymagane
CI + merge do main kończą zadanie. Ręczną regresję nowych funkcji Marcel
zbiera w jednym większym zadaniu na koniec sprintu (S3: SCRUM-152).
Nie czekamy na osobny podpis QA każdej karty. Błędy z regresji mają własne
zgłoszenia i PR-y. Funkcjonalne braki i nieudane CI nadal wymagają naprawy.

SCRUM-151 zamyka Task/Subtask wskazany kluczem poprawnej gałęzi po merge
do main; Story i epiki rozlicza PO po pełnym zakresie. Sam Approved nie
wyzwala zmiany. Wzmianka o kilku kluczach w PR nie zamyka ich wszystkich.
Merge częściowego dokumentu nie kończy niewykonanych decyzji lub spotkania.

| Karta | Dostarczone | Pozostały konkretny wynik / wykonawca |
| --- | --- | --- |
| SCRUM-48 | #161 na main, mapa sześciu AC w #215/SCRUM-185; dostawa lokalnych wiadomości przyjęta | Dawid: review #208, potem #215; Jakub: retarget #215 do main po #208, kontrola diffu/CI, merge po akceptacji i rozliczenie całej Story |
| SCRUM-49 | #31 na main; #162 dostarczony przez #161; kompletna mapa poniżej | Dawid lub Nazarewicz: niezależna ocena mapy/kodu, ewentualne rzeczywiste braki jako poprawki; Jakub: rozliczenie pełnego zakresu. SMTP ma osobny zakres 182 |
| SCRUM-113 | Inwentarz i częściowe ustalenia właściciela zapisane; konsultacje odroczone poza S3 | Jakub koordynuje tylko rzeczywiste decyzje po powrocie do zakresu; właściciel danych/konsultujący podejmują decyzje, Dawid ocenia wykonanie. Brak osobnego QA nie zastępuje polityki |
| SCRUM-128 | Start i drugi pomiar po siedmiu dniach dostarczone w #209 | Jakub/zespół: rozliczyć wybraną Story i faktycznie omówić wyniki; po uzupełnieniu całości Dawid: review, CI, merge #209 |
| SCRUM-178 | #166 na main, wspólne CI/smoke, [dwa potwierdzone wkłady](SCRUM-178-authorship-2026-11-30.md) | Dawid: wersja środowiska; Jakub/zespół: rzeczywiste demo i wynik Review. QA pozostaje zbiorczo w 152 |

## SCRUM-49 — sześć AC do istniejącego kodu i testów

| AC | Implementacja i dowód techniczny | Stan do niezależnej oceny |
| --- | --- | --- |
| Własny profil, dane/rola bez samodzielnej zmiany uprawnień | [profile.py](../../backend/app/modules/auth/profile.py), [ProfilePage.tsx](../../frontend/src/features/auth/ProfilePage.tsx); `test_profile_is_own_read_only_data_and_requires_a_session` w [test_profile.py](../../backend/tests/test_profile.py) | Kod jest w main; wymagany przegląd kompletności, nie ponowna implementacja |
| Aktualne hasło, polityka, rotacja cookie, odwołanie innych sesji i linków | `change_password`; testy `test_password_change_rotates_session_revokes_others_and_reset_tokens`, `test_bad_current_password_and_origin_do_not_revoke_sessions`, walidacja sekretów i limit prób w [test_profile.py](../../backend/tests/test_profile.py) | Lokalne testy i istniejący PostgreSQL CI; równoległość ma osobny test wymagający PostgreSQL |
| Logout-all, wygaśnięcie sesji i ochrona widoku | `logout_all`; `test_viewer_can_change_own_password_and_logout_every_device`; [profile-sessions.spec.ts](../../frontend/e2e/profile-sessions.spec.ts) i wspólny [drivers.spec.ts](../../frontend/e2e/drivers.spec.ts) | Wspólny przypadek 42/49 zaliczony przez runnera; nie nowy ręczny odbiór urządzeń |
| Potwierdzenie nowego adresu i notyfikacja hasła | `request_email_change` / `confirm_email_change`; [test_email_change.py](../../backend/tests/test_email_change.py): nowe konto/sesja, expiry/reuse, konflikty, awaria SMTP; [test_profile.py](../../backend/tests/test_profile.py): notyfikacja i awaria bez cofania hasła | #162 weszło do main z #161; lokalna dostawa przyjęta przez PO, operacyjne przełączenie Brevo osobno w 182 |
| Stany ładowania/błędu/sukcesu i wspólny UI | [ProfilePage.tsx](../../frontend/src/features/auth/ProfilePage.tsx), [profile-email-change.spec.ts](../../frontend/e2e/profile-email-change.spec.ts), [profile-sessions.spec.ts](../../frontend/e2e/profile-sessions.spec.ts) | Istnieją testy UI; Marcel dołącza scenariusze do zbiorczego QA sprintu |
| Testy API/UI, CI i review | #31 ma review Dawida, #162 review Marcela i dostarczenie przez #161; [CI main](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46165078644) i oddzielne CI końcowych PR-ów | Stary wynik nie zastępuje CI nowej rewizji; końcowe niezależne rozliczenie całej Story pozostaje jawne |

30.11 Codex uruchomił w izolowanym worktree kodu #208 testy `test_accounts`,
`test_profile`, `test_email_change` i `test_configuration_and_smtp`:
**76 PASS / 6 SKIP**, Python 3.13, SQLite i atrapa SMTP, 6,05 s. Sześć
testów PostgreSQL nie było uruchomionych lokalnie. To dodatkowy wynik
autora; właściwe kontrole PostgreSQL/E2E potwierdza CI dokładnej rewizji.
Nie wykonano nowej wysyłki ani zmian kont na VPS. [Scenariusze QA](../qa/SCRUM-49.md).

## SCRUM-113 — wejście przygotowane, decyzje nadal odroczone

[Arkusz](../privacy/SCRUM-113-decision-sheet.md) zachowuje częściowe fakty
i otwarte decyzje P01–P18. Jakub wskazuje właściwego zatwierdzającego,
wersję macierzy GPS/historii/eksportów, okresy i wyjątki retencji oraz regułę
po restore. Właściciel danych i konsultujący zapisują faktyczny wynik;
Dawid dopiero potem wykonuje 109/110/111. Ta notatka nie odwołuje odroczenia
konsultacji poza S3 ani nie zatwierdza polityki w imieniu właściciela.

## Prompty do przekazania zespołowi

### Dawid Hnat — review i dostarczenie zależności

> Jestem Dawid Hnat. Doprowadź technicznie do końca zależności pięciu kart
> S3 Jakuba: SCRUM-48/49/113/128/178. Przeczytaj bieżące Jira,
> CONTRIBUTING/DoD i pakiet SCRUM-S3-closeout-2026-11-30.md w PR #209.
> Najpierw niezależnie sprawdź #208/SCRUM-182: TLS, osobny login/nadawca,
> cztery typy wiadomości, testy i brak sekretów. Rozlicz rzeczywisty zakres
> operacji przed merge; jeśli operacje są osobnym późniejszym wynikiem,
> wydziel je jawnie przed zamknięciem całej karty. Następnie po #208 na main
> przestaw bazę #215/SCRUM-185 na main, sprawdź diff, aktualne CI i pełną
> mapę AC kont. Poprawki wymagają ponownego review końcowej wersji.
> Scalaj zwyczajnie dopiero po niezależnym Approved i zielonym wymaganym CI,
> zachowując autorstwo. Sprawdź faktyczne przejście 185 na Gotowe w Jira.
> Nie wymagaj osobnego QA każdej implementacji: regresja jest w 152.
> Dla 178 potwierdź rzeczywisty SHA środowiska i przyjmij dowód dwóch autorów
> jako dowód Git, bez zmiany dat. 209 pozostaje draft do prawdziwego
> omówienia zespołu i rozliczenia Story. W 113 uzupełniaj wykonalność
> techniczną, nie zatwierdzaj brakujących decyzji właściciela.
> Zapisz konkretnie wykonane kroki, SHA/CI, pozostałe braki i właścicieli.
> Bez automerge, bypassu ochrony main i nowej żywej wysyłki SMTP/WEBFLEET
> bez osobnego polecenia. Operacje infrastruktury wyłącznie w ich zadaniu.

### Jakub Nazarewicz — niezależna ocena kont/profilu

> Jestem Jakub Nazarewicz. Pomóż domknąć SCRUM-48 i SCRUM-49 z S3 Jakuba
> Czai. Przeczytaj aktualne Jira, DoD i mapy AC w PR #215 oraz pakiecie
> SCRUM-S3-closeout-2026-11-30.md z #209. Kod #31 i #161/#162 już jest na
> main — sprawdź jego rzeczywistą obecność, nie implementuj ponownie.
> Oceń niezależnie kompletność UI profilu, haseł, potwierdzenia e-maila,
> sesji i kont oraz istniejące testy dla wszystkich AC. Jeżeli znajdziesz
> realny błąd, zapisz dokładny scenariusz i przygotuj poprawkę z rzeczywistym
> kluczem zadania, testami i PR. Własnej poprawki nie zatwierdzaj sam.
> Zmianę frontendu sprawdź npm test/build i w przeglądarce zgodnie z AGENTS.
> Przekaż Jakubowi Czai wynik: każde AC, kod/test, PASS/FAIL/BLOCKED i SHA.
> Nie dodawaj osobnego podpisu QA jako bramy zamknięcia implementacji;
> Marcel prowadzi jedną regresję sprintu w 152. Potwierdzenie Review/demo
> wpisz wyłącznie po rzeczywistym udziale. Bez operacji na cudzych kontach,
> nowej wysyłki SMTP i zmian VPS bez odrębnego zakresu.

### Marcel Głowacki — jedno zbiorcze QA S3

> Jestem Marcel Głowacki. Doprowadź SCRUM-152 do rzeczywistego zbiorczego
> odbioru nowych funkcji S3. Przeczytaj Jira i pakiet z PR #209, w tym
> dowód autorstwa SCRUM-178. Ustal z Dawidem rzeczywisty SHA wspólnej wersji
> i dostępne syntetyczne środowisko. Dla kont/profilu przeprowadź aktywację,
> expiry/reuse, role/ostatniego admina, zmianę hasła i e-maila, logout-all
> i utratę dostępu drugiej niezależnej sesji; dołącz pozostałe funkcje S3
> zgodnie z aktualnym zakresem 152. Korzystaj z istniejących scenariuszy
> zamiast tworzyć osobny odbiór przed zamknięciem każdego zadania.
> Zapisz expected/actual, PASS/FAIL/BLOCKED, SHA, środowisko, datę i autora;
> dowód CI odróżnij od własnego wykonania. Błędy mają osobne zgłoszenia,
> priorytet i PR poprawek. Nie cofaj wszystkich gotowych implementacji
> tylko dlatego, że zbiorcze QA jest jeszcze otwarte. Własne zmiany sprawdza
> inna osoba. Po prawdziwym demo dołącz swój wynik do Review, bez fikcyjnych
> dat i podpisów. Bez nowej żywej wysyłki i użycia danych klientów.

### Jakub Czaja i zespół — pozostałe fakty

Na rzeczywistym Review/retro zapisać uczestników, datę, SHA, wynik demo
42/49 i omówienie obu pomiarów SCRUM-128. PO rozlicza pełne Story 48/49.
Dopiero po tych wynikach można zdjąć draft #209 i rozliczyć 128/178.
Po powrocie do odroczonego zakresu 113 właściwy właściciel/konsultujący
podejmuje decyzje, których wykonania nie może zastąpić agent ani reviewer.
