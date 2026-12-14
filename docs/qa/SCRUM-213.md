# SCRUM-213 — zdjęcia pojazdów w Safari

Na main e4624da `canvas.toBlob("image/webp")` w Safari zwraca PNG, ale upload używał stałej nazwy `zdjecie.webp`. Walidator backendu odrzucał niezgodność MIME i rozszerzenia jako INVALID_FILE_FORMAT, również dla wejściowego JPEG.

Poprawka dobiera rozszerzenie do rzeczywistego MIME przygotowanego blobu. Obsługuje PNG, JPEG i WebP; inne formaty wyniku są odrzucane. Nadal używa wspólnego przygotowania obrazu: dekodowanie, ograniczenie do 1024 px, ponowne kodowanie bez metadanych. Walidacja backendu pozostaje bez zmian.

Sprawdzenie 11.12.2026:

- npm test: 112 PASS po aktualizacji z main b46ca28. Regresja sprawdza JPEG/PNG/WebP na wejściu oraz rzeczywisty wynik canvas PNG/JPEG/WebP, zgodność części multipart i zwolnienie ImageBitmap.
- npm run build: PASS.
- Safari, lokalny podgląd rzeczywistej funkcji przygotowania: JPEG audi-a6.jpg -> `{"name":"zdjecie.png","type":"image/png","size":189460}`. Bez uploadu tego pliku na serwer.

Niezależna blokada development: przy poprawnym formacie API na e4624da zwraca UPLOAD_STORAGE_UNCONFIGURED. Trwały magazyn i rzeczywisty skaner wymagają aktywacji w SCRUM-202. Ta poprawka nie oznacza gotowości serwera do zapisu, nie wyłącza kwarantanny i nie zastępuje skanera atrapą. Końcowy retest wspólnego zapisu po wdrożeniu i aktywacji infrastruktury.
