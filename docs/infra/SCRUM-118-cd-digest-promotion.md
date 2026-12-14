# SCRUM-118 — Promocja sprawdzonego digestu obrazu we wspólnej ścieżce CD

## Zakres ścieżki CD (`.github/workflows/ci.yml`)
1. **Brak `docker build` na VPS:** zadanie `deploy` pobiera wyłącznie sprawdzony i przeskanowany artefakt `backend-image-${GITHUB_SHA}` z etapu `backend-image` (SCRUM-117).
2. **Weryfikacja digestu i pochodzenia przed wysyłką:** przed spakowaniem i wysłaniem paczki po SSH skrypt porównuje `sha256sum backend-image.tar.gz` z `backend-image.sha256` oraz potwierdza zgodność `commit` i `archive_sha256` w `backend-image.provenance.json` z bieżącym `GITHUB_SHA`.
3. **Przypięcie Actions:** kroki w zadaniach `deploy` i `smoke` używają pełnych SHA commitów GitHub Actions (zgodnie z bramkami SCRUM-95).
4. **Kolejność wdrożenia (expand / deploy / backfill / contract):**
   - **Pre-deploy (SCRUM-84):** potwierdzenie świeżej kopii bazy i plików przed migracją schematu.
   - **Expand:** `alembic upgrade head` (tylko zmiany addytywne kompatybilne wstecznie).
   - **Deploy:** `docker load` zweryfikowanego obrazu po digestcie, restart kontenerów, sprawdzenie `GET /api/health/ready` i `data-build-sha`.
   - **Smoke:** automatyczny `Post-deploy smoke` (`verify_deployment.py` + `verify_sprint3_features.py`).
   - **Contract / Rollback:** usunięcie starych kolumn wyłącznie w osobnej migracji po potwierdzeniu stabilności; w razie rollbacku wracamy do poprzedniego digestu obrazu na tym samym rozszerzonym schemacie (bez stratnego `alembic downgrade`).

*(Uwaga: niniejszy dokument i zmiana workflow nie wykonują operacji na VPS i nie aktywują zewnętrznego registry.)*
