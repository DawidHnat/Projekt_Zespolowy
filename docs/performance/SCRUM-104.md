# SCRUM-104 — powtarzalny pomiar bazowy Fleet-Flow

## Zakres tego przyrostu

Wykorzystujemy istniejące narzędzia z [backendu](../../backend/README.md)
na osobnym runnerze i dedykowanej bazie syntetycznej PostgreSQL 17
`fleet_flow_test_benchmark`. Bez danych klienta, VPS, żywego WEBFLEET i SMTP.
Workflow [Synthetic fleet baseline](../../.github/workflows/synthetic-fleet-baseline.yml)
ma charakter pomiarowy i nie zmienia Required CI ani progów ochrony main.

Wyniki są przypięte do testowanego SHA oraz konkretnego przebiegu Actions.
Workflow rejestruje wersje Pythona i PostgreSQL, architekturę, dostępne CPU
i pamięć runnera; surowe raporty JSON są dostępne w logach i artefakcie.
Porównanie SQL odbywa się w jednym procesie i w tej samej bazie.

## Wynik pomiaru z 6 grudnia 2026

Dowody: [benchmark 47681859919](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/47681859919/job/146184519039),
[Frontend build](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/47681859855/job/146184519345)
i [Required CI](https://github.com/DawidHnat/Projekt_Zespolowy/actions/runs/47681859855/job/146186294511).
Head `578b00d94540a03c7d4f050b6c9912abcf8efe9c`, testowany merge
`10805a8d0faf2271770be70e7895b11fa061efaa`. Runner GitHub Actions,
Ubuntu 26.04 x86_64, 4 CPU, 15983 MiB RAM runnera, Python 3.13.18,
PostgreSQL 17.12. Rozgrzewka i 20 prób dla każdego rozmiaru.

| Pojazdy | SQL historyczny mediana / p95 (ms) | SQL po optymalizacji mediana / p95 (ms) | HTTP lista p95 (ms) | HTTP mapa p95 (ms) | HTTP summary p95 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 7,73 / 8,66 | 4,69 / 6,68 | 52,95 | 48,94 | 45,98 |
| 1 000 | 78,19 / 131,34 | 10,98 / 13,42 | 52,98 | 28,32 | 47,16 |
| 10 000 | 1155,21 / 1236,82 | 77,26 / 125,11 | 66,97 | 284,16 | 55,06 |

| Pojazdy | JSON lista (B) | JSON mapa (B) | JSON summary (B) | Pełne rekordy ORM przed / po |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 19918 | 24063 | 158 | 300 / 25 |
| 1 000 | 19919 | 239165 | 160 | 3000 / 25 |
| 10 000 | 19920 | 2390167 | 162 | 30000 / 25 |

Zestaw trzech odczytów: 3 SELECT historycznie i 6 po optymalizacji;
znaczniki mapy nadal obejmują całą flotę. Wynik przy 10 tys. pojazdów
wskazuje mapę jako kandydat do dalszego pomiaru, nie uzasadnia automatycznie
wprowadzenia Redis ani mikroserwisów. Zmiana mediany/p95 nie jest porównaniem SLA.

### Rozmiary wybranych assetów frontendu

| Asset (Vite) | kB | gzip kB |
| --- | ---: | ---: |
| index JS | 612,90 | 182,51 |
| index CSS | 122,01 | 22,99 |
| VehicleMap JS | 778,51 | 208,08 |
| VehicleMap CSS | 41,79 | 5,62 |
| shared JS | 590,39 | 162,08 |
| worker JS | 784,78 | nie podano |

Build zakończony SUCCESS, z ostrzeżeniem chunków powyżej 500 kB.
To rozmiary konkretnych wygenerowanych assetów, nie łączny transfer
pierwszego ekranu ani pomiar renderowania na urządzeniu. Pomiary CPU/RAM
bazy, współbieżności oraz UI pozostają do wykonania. RAM runnera nie jest
pomiarem zużycia pamięci PostgreSQL.

## Plan pomiaru i stan

| Scenariusz | Parametry | Wynik |
| --- | --- | --- |
| SQL historyczny / zoptymalizowany | 100, 1 000, 10 000 pojazdów; rozgrzewka + 20 prób; mediana, p95, SELECT, liczba rekordów i EXPLAIN BUFFERS | PASS — wykonanie pomiaru 06.12; bez zatwierdzonego budżetu |
| HTTP lista / mapa / summary | 100, 1 000, 10 000 pojazdów; loopback, jedna sesja, rozgrzewka + 20 prób; p95 i bajty JSON | PASS — wykonanie pomiaru 06.12; bez zatwierdzonego budżetu |
| Różne statusy, braki GPS, wiele sesji, obciążenie DB CPU/RAM | pełny generator i runner SCRUM-122 | BLOCKED |
| Renderowanie UI i wielkość bundla | osobny raport z tym samym SHA | częściowy: rozmiary assetów PASS; renderowanie NOT RUN |
| Budżety i próg regresji | decyzja zespołu po porównywalnych pomiarach | BLOCKED |

Historyczne pomiary: [SCRUM-97](SCRUM-97.md). Nie utożsamiamy mediany
historycznych pięciu prób z nowym p95 ani lokalnego HTTP z SLA sieci/VPS.
Wynik jednego runnera nie ustala stabilnej bramy regresji. Liczbę prób,
warunki rozgrzewki, wersje i rozrzut należy zachować; budżety wymagają
zatwierdzenia po powtórzeniu pomiarów. SCRUM-122 należy do Dawida —
ten przyrost nie zastępuje jego docelowego generatora ani nie zamyka 104.

Lokalne odtworzenie: instrukcja w backend/README.md. Uruchomienie wyłącznie
w dedykowanej, zmigrowanej bazie localhost; nie używać produkcyjnych URL.
