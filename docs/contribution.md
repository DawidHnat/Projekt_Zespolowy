# Wkład zespołu w Sprint 3

**20.11.2026 07:15:30.480 – 09.12.2026 09:09:00.106 CET** (Europe/Warsaw).
Dla sprintu „FF Sprint 3 - dane i konta” w [Jirze](https://fleet-flow.atlassian.net/browse/SCRUM-175)
przyjęliśmy faktyczne zamknięcie (`completeDate`). Planowany termin przypadał 27.11.

| Osoba | Commity bez merge | Scalone PR-y | Do main | Do innych gałęzi | Review cudzych PR-ów | Różne cudze PR-y z review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Jakub Czaja | 71 | 48 | 31 | 17 | 187 | 78 |
| Dawid Hnat | 27 | 15 | 6 | 9 | 106 | 78 |
| Jakub Nazarewicz | 32 | 13 | 8 | 5 | 38 | 30 |
| Marcel Głowacki | 36 | 16 | 15 | 1 | 71 | 49 |
| **Zespół** | **166** | **92** | **60** | **32** | **402** | — |

GitHub zwrócił **118 scalonych PR-ów**. Zespół utworzył 92, a Dependabot 26.
W historii Git było 188 commitów bez merge, w tym 20 Dependabota i 2 Copilota.
Tabela obejmuje tylko cztery osoby. Ostatniej kolumny nie sumujemy, bo kilka
osób mogło przejrzeć ten sam PR.

## Jak odtworzyć wynik

W katalogu głównym pełnego klonu zespołu, z Pythonem 3 i zalogowanym GitHub CLI,
uruchom [skrypt raportu](../scripts/contribution_s3.py). Pobiera dane na nowo,
bez lokalnych kopii odpowiedzi API. W płytkim klonie najpierw wykonaj
`git fetch --unshallow origin`.

```bash
git fetch origin
python3 scripts/contribution_s3.py
```

W UTC sprint trwał od `2026-11-20T06:15:30.480Z` do `2026-12-09T08:09:00.106Z`.
Git i GitHub podają czasy tych zdarzeń w pełnych sekundach. Pierwszą sekundą
w oknie jest więc 06:15:31 UTC, a ostatnią 08:09:00 UTC. Obie wliczamy.

### Commity

Liczymy według autora i czasu zapisania commitu przez committera. Używamy
[ostatniego stanu main przed zamknięciem](https://github.com/DawidHnat/Projekt_Zespolowy/commit/859ea43c16f10e3398d0b5234d3693bface87c0f),
aby późniejsze scalenia starszych commitów nie zmieniły wyniku.

```bash
git rev-list --first-parent -1 --before=2026-12-09T08:09:00Z origin/main
git shortlog -sn --no-merges --since-as-filter=2026-11-20T06:15:31Z \
  --until=2026-12-09T08:09:00Z 859ea43c16f10e3398d0b5234d3693bface87c0f
```

Jakub Czaja ma dwa podpisy w Git, `Jakub Czaja` (69) i `jczaja51` (2).
PO potwierdził 14.12.2026, że `DawidHnat` i `dawidhstud` należą do Dawida Hnata
([przykład powiązania](https://github.com/DawidHnat/Projekt_Zespolowy/commit/401eed1521a638ba977450dcf9c54da468030769)).
Łączymy te konta także przy wykluczaniu własnych review.
Pozostałe loginy to `jnazarewiczs` (Jakub Nazarewicz) i `mglowacki0` (Marcel Głowacki).

### Scalone PR-y

Każdy numer PR liczymy raz według autora i daty scalenia (`mergedAt`).
Kolumny „Do main” i „Do innych gałęzi” składają się na „Scalone PR-y”.
Poniższe polecenie obejmuje całą listę. Wymagany do oddania wariant
z `--limit 100` pomija 18 wyników.

```bash
gh pr list --state merged --search 'merged:2026-11-20T06:15:31Z..2026-12-09T08:09:00Z' \
  --limit 1000 --json number,author,baseRefName,mergedAt
```

### Przeglądy cudzych PR-ów

Sprawdziliśmy 156 PR-ów ze wszystkich stanów, również otwarte i zamknięte
bez scalenia. Skrypt pobiera wszystkie strony przeglądów dla każdego numeru.
Przykład drugiego polecenia dotyczy PR-a #165.

```bash
gh pr list --state all --search 'created:<=2026-12-09T08:09:00Z updated:>=2026-11-20T06:15:31Z' \
  --limit 1000 --json number,author,baseRefName,mergedAt
gh api --paginate --slurp 'repos/{owner}/{repo}/pulls/165/reviews?per_page=100'
```

Liczymy każdy wysłany przegląd innej osoby według `submitted_at` w oknie sprintu,
w tym `APPROVED`, `CHANGES_REQUESTED`, `COMMENTED` i później odwołane `DISMISSED`.
Pomijamy szkice `PENDING` i zwykłe komentarze w dyskusji. Dwa przeglądy tego
samego PR-a przez jedną osobę zwiększają jej wynik review o dwa, a liczbę
różnych PR-ów o jeden.
