# SCRUM-122 — Generator syntetycznej floty i runner obciążenia HTTP/DB

Narzędzie `backend/tools/load_runner.py` służy do powtarzalnego generowania syntetycznej floty (`100` / `1000` / `10000` pojazdów) oraz pomiaru opóźnień HTTP (`p50`/`p95`/`max`) i liczby zapytań SQL dla endpointów listy (`/api/v1/fleet/vehicles`), mapy (`/api/v1/fleet/map`) i podsumowania (`/api/v1/fleet/summary`).

## Bezpieczeństwo (blokada środowisk niesyntetycznych)
- Runner **odmawia pracy** dla dowolnego hosta HTTP/DB innego niż `127.0.0.1` / `localhost` / `::1` (nigdy nie uruchamia się przeciwko VPS ani produkcji).
- Nazwa bazy PostgreSQL musi jawnie zawierać `test`, `synth` lub `bench`.

## Profil danych syntetycznych
- 15% pojazdów bez żadnych pomiarów (brak telemetrii),
- 15% pojazdów ze starymi pomiarami (> 4 h),
- 10% pojazdów bez współrzędnych GPS,
- 10% pojazdów nieaktywnych (`active=False`),
- pozostałe: mieszanka pojazdów w ruchu i na postoju.

## Zapisywane metadane
Każdy przebieg zapisuje `git_sha`, wersję Pythona, platformę, rozmiar floty, liczbę sesji/iteracji oraz znacznik czasu UTC. Rzeczywiste pomiary odbiorcze i ocena pozostają w niezależnym zadaniu `SCRUM-123`.
