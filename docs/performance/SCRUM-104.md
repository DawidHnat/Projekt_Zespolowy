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

## Plan pomiaru i stan

| Scenariusz | Parametry | Wynik |
| --- | --- | --- |
| SQL historyczny / zoptymalizowany | 100, 1 000, 10 000 pojazdów; rozgrzewka + 20 prób; mediana, p95, SELECT, liczba rekordów i EXPLAIN BUFFERS | NOT RUN — oczekiwanie na przebieg |
| HTTP lista / mapa / summary | 100, 1 000, 10 000 pojazdów; loopback, jedna sesja, rozgrzewka + 20 prób; p95 i bajty JSON | NOT RUN — oczekiwanie na przebieg |
| Różne statusy, braki GPS, wiele sesji, obciążenie DB CPU/RAM | pełny generator i runner SCRUM-122 | BLOCKED |
| Renderowanie UI i wielkość bundla | osobny raport z tym samym SHA | NOT RUN |
| Budżety i próg regresji | decyzja zespołu po porównywalnych pomiarach | BLOCKED |

Historyczne pomiary: [SCRUM-97](SCRUM-97.md). Nie utożsamiamy mediany
historycznych pięciu prób z nowym p95 ani lokalnego HTTP z SLA sieci/VPS.
Wynik jednego runnera nie ustala stabilnej bramy regresji. Liczbę prób,
warunki rozgrzewki, wersje i rozrzut należy zachować; budżety wymagają
zatwierdzenia po powtórzeniu pomiarów. SCRUM-122 należy do Dawida —
ten przyrost nie zastępuje jego docelowego generatora ani nie zamyka 104.

Lokalne odtworzenie: instrukcja w backend/README.md. Uruchomienie wyłącznie
w dedykowanej, zmigrowanej bazie localhost; nie używać produkcyjnych URL.
