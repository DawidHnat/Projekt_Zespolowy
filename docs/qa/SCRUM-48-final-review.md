# SCRUM-48 — końcowa ocena kont, aktywacji i ról

[Story SCRUM-48](https://fleet-flow.atlassian.net/browse/SCRUM-48) pozostaje
**W trakcie weryfikacji**. Ten pakiet skupia końcową ocenę pełnego zakresu
Story w jednym miejscu. Nie dopisuje odbioru QA ani decyzji reviewera.
Przygotował Codex na polecenie Jakuba Czai, **30.11.2026**.

## Decyzja PO: implementacja i QA osobno

30.11.2026 Jakub Czaja wybrał wydzielenie zadania implementacyjnego
[SCRUM-185](https://fleet-flow.atlassian.net/browse/SCRUM-185).
Jego końcowy PR używa gałęzi `codex/SCRUM-185-account-implementation-review`.
To jedyny klucz zadania, które ma zamknąć zdarzenie merge tego PR-a.

**SCRUM-185:** kompletny zakres implementacji i pakiet przekazania do oceny →
niezależny review + zielone wymagane CI + zwykły merge do main → Gotowe
według istniejącej reguły SCRUM-151 dla zadań/podzadań. Rzeczywisty diff
finalizuje dokumentację i przekazanie już istniejącego kodu; nie tworzy
ponownie implementacji #161. Reviewer sprawdza zakres i wyniki testów kodu.
Warunkiem zakończenia SCRUM-185 nie jest ukończenie ręcznej regresji sprintu.

**SCRUM-152:** Marcel zapisuje osobno rzeczywisty ręczny wynik QA kont
i regresji wspólnego wydania. **SCRUM-48:** pozostaje Story; jej pełne
zamknięcie obejmuje właściwe kryteria Story i nie jest automatycznym skutkiem
merge SCRUM-185. Operacje SMTP/powrotu zachowują własny wynik w SCRUM-182.
Ta decyzja nie dopisuje PASS ani nie zmienia estymaty lub sprintu rodzica.

PO doprecyzował 30.11: ręczne QA nowych funkcji jest jednym większym
odbiorem na koniec sprintu, nie osobną bramą każdej implementacji lub Story.
Reviewer ocenia kompletność kodu i automatycznych testów, PO rozlicza pełny
zakres Story, a Marcel zachowuje niezależny rzeczywisty wynik w SCRUM-152.
Brak ręcznego wyniku nie jest PASS; nie wstrzymuje jednak sam w sobie
zamknięcia kompletnej implementacji. Wykryta regresja ma własną kartę i PR.

### Warunki Gotowe zadania implementacyjnego SCRUM-185

- [ ] Reviewer potwierdził cały zadeklarowany zakres implementacji oraz mapę AC do kodu/testów.
- [ ] Końcowy SHA ma aktualne niezależne Approved i zielone wymagane CI.
- [ ] Zależny kod #208 jest w main, a bazę końcowego PR-a przestawiono na main i sprawdzono rzeczywisty diff.
- [ ] Nie ma otwartych uwag blokujących; sprawdzono reguły main, dokumentację i adekwatne dowody migracji.
- [ ] PR całego SCRUM-185 scalono zwykłą drogą do main.
- [ ] Odczytano rzeczywisty wynik reguły Jira: SCRUM-185 Gotowe; nie zamknięto przez nią Story ani QA.

Samo Approved nie wyzwala istniejącej reguły — wyzwalaczem jest merge.
Nie deklarujemy wyniku przyszłego zdarzenia jako już przetestowanego.

## Wersja do oceny i droga PR

Implementacja administracji kontami została dostarczona przez
[#161](https://github.com/DawidHnat/Projekt_Zespolowy/pull/161), head
`97973e2be209b42f538f9fd0a5c5e8ed29079522`, Approved Dawida i merge
`e19a713031429ac2e4d591bd99e5e62a0bb10ee7`. Potwierdzanie adresu z #162
weszło razem z tą gałęzią. Obie funkcje są w main
`13a40c3b31120b39fe3757a35de114f4a0863b32`.

Końcowy PR odbioru bazuje na
[#208 / SCRUM-182](https://github.com/DawidHnat/Projekt_Zespolowy/pull/208),
`24c534996d90ba829a0e10427f1196dc8bf37c12`. Własny diff tego PR-a to pakiet
oceny; nie kopiuje on ponownie kodu administracji lub transportu SMTP.
Po zwykłym merge #208 należy przestawić bazę końcowego PR-a na `main`,
sprawdzić jego rzeczywisty diff i bieżące CI. Merge do gałęzi #208 nie kończy
Story. Nie należy obchodzić review, wykonywać force push ani włączać automerge.

Ostatni odczyt bazy 30.11: #208 ma zielone
[Required CI](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46172315416/job/141067703443)
na testowanym merge `9811b89aaa1654a3ca86455d785cec02438feadf`.
[Pierwsza próba](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46172315416/attempts/1)
miała FAIL odtworzenia akcentu; [retest tego samego SHA](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/46172315416/attempts/2)
przeszedł (desktop 97 PASS, 2 dozwolone SKIP i mapa 2/2). To zapis dowodów
runnera na danych syntetycznych, nie nowe ręczne QA w tej sesji.
Końcowy PR musi mieć własne aktualne kontrole — zielony wynik bazy ich nie zastępuje.

## Mapa wszystkich kryteriów akceptacji

Scenariusze szczegółowe, znaczenie ról i kontrakt są w [SCRUM-48.md](SCRUM-48.md).
Poniższa tabela wskazuje istniejące testy, które reviewer sprawdza razem
z kodem. Obecność testu nie jest podpisem wykonania niezależnego odbioru.

| Kryterium Story | Co ocenia reviewer / oczekiwany wynik | Istniejący dowód techniczny |
| --- | --- | --- |
| Panel i cztery stany konta | Administrator dodaje/edytuje dane, login, rolę i stan; konflikt identyfikatora lub wersji daje 409; hasła/tokeny nie są zwracane w panelu | [test_accounts.py](../../backend/tests/test_accounts.py): `test_admin_validates_origin_identifiers_and_versions_without_returning_credentials`; [E2E administracji](../../frontend/e2e/account-administration.spec.ts) |
| Aktywacja i pierwsze hasło | Odbiorca sam ustawia hasło; osobny hash jednorazowego linku, poprawna aktywacja; wygasły lub użyty link odrzucony; równoległe użycie ma jednego zwycięzcę | `test_activation_uses_own_one_time_link_and_allows_login_by_email`, `test_expiry_and_blocked_pending_accounts_require_a_fresh_link`, `test_postgres_concurrent_activation_uses_link_exactly_once` w [test_accounts.py](../../backend/tests/test_accounts.py) |
| Logowanie loginem/e-mailem i odmowy | Aktywne konto loguje się oboma identyfikatorami, pozostałe stany są odrzucane neutralnie; identyfikatory Unicode i limity zachowują spójność | [test_accounts.py](../../backend/tests/test_accounts.py): aktywacja, Unicode i `test_email_alias_shares_rate_bucket_and_ambiguous_legacy_email_is_neutral`; [test_auth.py](../../backend/tests/test_auth.py) |
| Macierz ról i egzekwowanie API | Każda operacja administracyjna wymaga admin; editor/viewer i anonimowy nie odczytują ani nie zmieniają kont przez bezpośrednie API | Macierz PO z 21.11 w [SCRUM-48.md](SCRUM-48.md); `test_admin_authorization_applies_to_every_account_operation` w [test_accounts.py](../../backend/tests/test_accounts.py) i E2E z odmową 403 |
| Zmiana roli/blokada i ostatni administrator | Dotychczasowe sesje tracą dostęp; ponowne logowanie respektuje stan/rolę; również przy równoległych operacjach pozostaje aktywny administrator | `test_role_and_blocking_revoke_existing_sessions_and_preserve_last_admin`, `test_postgres_concurrent_admin_changes_cannot_remove_both_admins` w [test_accounts.py](../../backend/tests/test_accounts.py) |
| Testy API/UI, CI i niezależne review; QA sprintu osobno | Inny developer potwierdza kompletność kodu/testów i końcowe CI; Marcel wykonuje ręczne scenariusze w zbiorczej regresji sprintu | [test_accounts.py](../../backend/tests/test_accounts.py), [E2E](../../frontend/e2e/account-administration.spec.ts), [scenariusze do QA sprintu](SCRUM-48.md); ręczny wynik wyłącznie w [SCRUM-152](https://fleet-flow.atlassian.net/browse/SCRUM-152), bez osobnego podpisu QA tej Story przed Gotowe |

Migracje/restore mają zachowane dowody w #161 i
[tabeli SCRUM-128](https://fleet-flow.atlassian.net/browse/SCRUM-128?focusedCommentId=10585).
Reviewer potwierdza ich adekwatność do końcowej wersji i ograniczenia powrotu;
nie przypisujemy historycznemu wynikowi nowego czasu wykonania.

## Końcowy odbiór pełnej Story SCRUM-48 — osobno od SCRUM-185

Reviewer: **Dawid Hnat**, ewentualnie inny developer niezależny od autora.
Zbiorcza regresja sprintu: **Marcel Głowacki**. Zakres i status Story:
**Jakub Czaja**. Ocena dotyczy kompletności kont/aktywacji/ról i dowodów
technicznych. Ręczne QA kont jest częścią SCRUM-152, z własnym statusem;
nie jest osobnym warunkiem zamknięcia tej Story. Funkcjonalnego braku,
otwartej uwagi review lub awarii obowiązkowego CI nie zastępuje ta decyzja.

- [ ] Reviewer sprawdził wszystkie sześć kryteriów, bieżący diff i dokumentację.
- [ ] Wszystkie funkcjonalne AC mają kod i adekwatne testy; rzeczywiste braki są naprawione, a zakres ręcznej regresji przekazany do SCRUM-152.
- [ ] Reviewer zapisał aktualne Approved na końcowym SHA i brak otwartych uwag blokujących.
- [ ] Wymagane CI końcowego PR-a jest zielone po aktualizacji bazy do main.
- [ ] Potwierdzono faktyczne reguły ochrony main; brak uprawnień do ich odczytu nie jest PASS.
- [ ] Zależność #208 została dostarczona do main, a jej wymagane operacyjne warunki są rozliczone w SCRUM-182.
- [ ] Końcowy PR trafił do main; zapisano commit i link do wyniku pełnej oceny.
- [ ] Jakub Czaja lub uprawniony odbiorca ustawił Story SCRUM-48 na Gotowe na podstawie tej oceny.

**Reguła statusu:** samo Approved nie zamyka zgłoszenia.
[Obecna automatyzacja SCRUM-151](https://fleet-flow.atlassian.net/browse/SCRUM-151)
działa po merge do main dla zadań/podzadań i pomija Story.
SCRUM-48 zachowuje typ Story; końcowe Gotowe ustawiamy ręcznie po pełnym
rozliczeniu pełnego zakresu i dostarczeniu do main, zgodnie z [DoD](../../DEFINITION_OF_DONE.md).
Merge SCRUM-185 nie zastępuje tych kryteriów Story. PR nie zmienia
automatyzacji, typu Story ani estymaty/sprintu.

## Format wyniku oceniającego

| Pole | Do wpisania po rzeczywistej ocenie |
| --- | --- |
| Wykonawca i data | Imię, rola i faktyczny czas |
| Wersja | Końcowy head/merge SHA i link PR |
| Środowisko | Izolowane syntetyczne środowisko; wskazać przeglądarki/profile |
| Kryteria | Każde AC: oczekiwane, rzeczywiste, PASS/FAIL/BLOCKED, dowód |
| Braki | Właściciel poprawki, zgłoszenie i retest; bez ukrywania FAIL |
| Decyzja | Odbieram pełne SCRUM-48 / nie odbieram, z konkretną przyczyną |

## Poczta i zakres odrębny

PO zaakceptował dostawę czterech wiadomości z lokalnej FastAPI mimo SPAM.
Ten element nie wymaga obecnie Inbox ani ponownej diagnostyki nagłówków.
Nie jest to wynik VPS lub ręcznego QA. Wygląd i stopkę Jakub Czaja wykona
później w [SCRUM-184](https://fleet-flow.atlassian.net/browse/SCRUM-184).
Nie blokuje to akceptowanej dostawy. Operacyjne przełączenie SMTP/powrót
pozostaje w SCRUM-182; pełny profil jest osobną SCRUM-49, a przyszłe zasady
dostępu do rzeczywistych danych — SCRUM-113. Nie dopisujemy ich akceptacji.

Testy zapisu, awarii i migracji korzystają z danych syntetycznych oraz
izolowanego PostgreSQL, a poczta z atrapy. Żywy SMTP/WEBFLEET wymaga osobnego
polecenia; dla nowej wysyłki także potwierdzenia testowego odbiorcy.

## Nowe sprawdzenie autora — 30.11.2026

Codex na polecenie Jakuba Czai uruchomił w izolowanym worktree testy
`test_accounts.py`, `test_profile.py`, `test_email_change.py` i
`test_configuration_and_smtp.py`: **76 PASS, 6 SKIP** w 6,05 s,
Python 3.13, SQLite i atrapa poczty. Sześć SKIP to jawne testy współbieżności
PostgreSQL; nie zastępuje ich ten wynik. Nie uruchomiono żywej poczty ani API.
Własne CI końcowej rewizji PR ma osobno potwierdzić PostgreSQL i E2E.
