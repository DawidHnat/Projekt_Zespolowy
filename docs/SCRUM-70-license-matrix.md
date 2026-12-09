# SCRUM-70 — macierz zgodności kategorii prawa jazdy z pojazdem

**Wersja reguł w kodzie:** `pl-2026-12-02-v2-proposal`
**Status zatwierdzenia biznesowego:** **Potwierdzona przez Product Ownera (`po_confirmed = true`, 08.12.2026, `SCRUM-70` komentarz `10820`)** — akceptacja zakresu aplikacji i udokumentowanych ograniczeń (bez samodzielnej oceny prawnych uprawnień konkretnej osoby).
**Źródła urzędowe (RP):**
- [gov.pl — Kategorie prawa jazdy](https://www.gov.pl/web/infrastruktura/kategorie-prawa-jazdy)
- [Ustawa z dnia 5 stycznia 2011 r. o kierujących pojazdami — tekst jednolity Dz.U. 2025 poz. 1226 (ELI)](https://eli.gov.pl/api/acts/DU/2025/1226/text/U/D20251226Lj.pdf) — art. 6 (zakres uprawnień kategorii prawa jazdy na terytorium RP; przed finalną akceptacją zweryfikować aktualny stan zmian i wejścia w życie).

## 1. Zasady kluczowe (decyzja PO z Etapu 01)

1. **Trzy jawne stany oceny:**
   - `compatible` (`Zgodne`) — kierowca posiada wpisane kategorie, pojazd ma kompletne wymagania objęte regułą, a uprawnienia kierowcy pokrywają wymaganą kategorię.
   - `incompatible` (`Niezgodne`) — kategorie kierowcy i wymagania pojazdu są znane i potwierdzają brak uprawnień. **Blokuje nowe przypisanie kierowcy oraz wybór kierowcy przejazdu (`409 LICENSE_INCOMPATIBLE`), również w bezpośrednim wywołaniu API.**
   - `unverified` (`Niezweryfikowane`) — brak danych lub przypadek spoza pokrycia automatycznych reguł (np. brak kategorii kierowcy, brak DMC, brak liczby miejsc pasażerskich, brak długości autobusu `9..16` miejsc `missing_vehicle_length`, motocykle/czterokołowce bez jawnego wyjątku). **Zapis dozwolony wyłącznie z widocznym ostrzeżeniem, nigdy jako `compatible`.**
2. **Zakaz zgadywania z etykiety `"ciężarowy"` i zakaz porównywania alfabetycznego:**
   - Lekkie pojazdy `N1` o `DMC <= 3500 kg` z wpisem `"ciężarowy"` wymagają kategorii **`B`**, a bez DMC dają `unverified` (`missing_vehicle_dmc`).
   - Porównywanie napisów kategorii (`"D" > "C"`) nie jest nigdy stosowane.
3. **Znaczenie pola `passenger_seats` (art. 6 ust. 1 pkt 6, 9, 10):**
   - `passenger_seats` oznacza **liczbę miejsc pasażerskich bez miejsca kierowcy**:
     - `<= 8` miejsc pasażerskich (łącznie do 9 osób z kierowcą) — nie klasyfikuje pojazdu jako autobus (obowiązuje kryterium DMC: `B`/`C1`/`C`).
     - `9..16` miejsc pasażerskich i `vehicle_length_m <= 8,00 m` -> **`D1`** (brak `vehicle_length_m` -> `unverified` / `missing_vehicle_length`).
     - `9..16` miejsc pasażerskich i `vehicle_length_m > 8,00 m` albo `> 16` miejsc pasażerskich -> **`D`**.

## 2. Tabela pokrycia i wyznaczania wymaganej kategorii (`vehicle_license_requirement`)

| Klasa / parametry pojazdu | Warunek w kartotece `vehicles` | Kategoria podstawowa | Z przyczepą ciężką (`tows_heavy_trailer = true`) | Gdy brakuje parametru |
| --- | --- | --- | --- | --- |
| Jawny wyjątek na karcie pojazdu | `required_category_override` ustawione (`AM`–`T`, edycja `editor`/`admin`) | Wartość `required_category_override` | `+E` dla `B`/`C1`/`C`/`D1`/`D` | — |
| Ciągnik rolniczy / wolnobieżny | `vehicle_type` = `ciągnik` / `ciągnik rolniczy` / `tractor` | `T` | `T` | — |
| Motocykl / motorower / czterokołowiec | `vehicle_type` = `motocykl` / `motorower` / `skuter` / `quad` | Wymaga `required_category_override` (`AM`/`A1`/`A2`/`A`/`B1`) ze względu na moc (kW) i stosunek mocy do masy | — | `unverified` (`missing_vehicle_requirements`) |
| Autobus (`vehicle_type = autobus` lub `passenger_seats > 8`) | `9..16` miejsc i `vehicle_length_m <= 8,00 m` -> `D1`; `> 8,00 m` lub `> 16` miejsc -> `D` | `D1` lub `D` | `D1+E` / `D+E` | `unverified` (`missing_passenger_seats` lub `missing_vehicle_length`) |
| Pojazd samochodowy `<= 3500 kg` DMC | `gross_weight_kg <= 3500` | `B` | `B+E` | `unverified` (`missing_vehicle_dmc`) |
| Pojazd samochodowy `3501–7500 kg` DMC | `3501 <= gross_weight_kg <= 7500` | `C1` | `C1+E` | `unverified` (`missing_vehicle_dmc`) |
| Pojazd samochodowy `> 7500 kg` DMC | `gross_weight_kg >= 7501` | `C` | `C+E` | `unverified` (`missing_vehicle_dmc`) |

## 3. Uproszczenie przyczep i jawna tabela wyjątków poza automatycznym pokryciem

| Obszar / wyjątek | Zakres ustawowy (art. 6) | Zachowanie w Fleet-Flow (`pl-2026-12-02-v2-proposal`) |
| --- | --- | --- |
| Przyczepa lekka (`<= 750 kg`) i zespół `B` do `3500 kg` | Kat. `B` obejmuje pojazd `<= 3500 kg` z przyczepą lekką `<= 750 kg` albo z inną przyczepą przy łącznym DMC zespołu `<= 3500 kg`. | Pole `tows_heavy_trailer = false` obejmuje jazdę bez przyczepy lub z przyczepą lekką; `tows_heavy_trailer = true` oznacza stałą konfigurację wymagającą `+E` (przyczepa > 750 kg przekraczająca limit zespołu). |
| Kod `96` (zespół `B` o DMC `3501–4250 kg`) | Wymaga dodatkowego wpisu kodu 96 w prawie jazdy (poza standardową listą 16 kategorii). | Poza pokryciem automatycznym -> operator stosuje jawny `required_category_override` lub weryfikuje ręcznie (brak automatycznego `compatible`). |
| Pojazdy specjalne, wolnobieżne, zestawy rolnicze wieloprzyczepowe, ograniczenia wiekowe/kody medyczne | Zależne od homologacji, DMC zespołu lub wpisów w kolumnie 12 prawa jazdy. | Poza pokryciem automatycznym -> wymagają jawnego `required_category_override` lub pozostają `unverified`. |
| Motocykle/skutery/czterokołowce (`AM`/`A1`/`A2`/`A`/`B1`) | Zależne od pojemności, mocy (kW), stosunku kW/kg i stażu kat. `B` (art. 6 ust. 3 pkt 4 — 125 cm³ po 3 latach kat. B). | Bez `required_category_override` zawsze `unverified` (`missing_vehicle_requirements`), bez zgadywania stażu prawa jazdy. |

## 4. Hierarchia zawierania się uprawnień (`IMPLIED_CATEGORIES`)

| Posiadana kategoria | Uprawnia w macierzy do kategorii |
| --- | --- |
| `AM` | `AM` |
| `A1` | `A1`, `AM` |
| `A2` | `A2`, `A1`, `AM` |
| `A` | `A`, `A2`, `A1`, `AM` |
| `B1` | `B1`, `AM` |
| `B` | `B`, `B1`, `AM` |
| `B+E` | `B+E`, `B`, `B1`, `AM`, `T` |
| `C1` | `C1` |
| `C1+E` | `C1+E`, `C1`, `B+E`, `T` |
| `C` | `C`, `C1` |
| `C+E` | `C+E`, `C`, `C1+E`, `C1`, `B+E`, `T` *(oraz `D+E` / `D1+E`, gdy kierowca posiada równocześnie `D` / `D1`)* |
| `D1` | `D1` |
| `D1+E` | `D1+E`, `D1`, `B+E`, `T` |
| `D` | `D`, `D1` |
| `D+E` | `D+E`, `D`, `D1+E`, `D1`, `B+E`, `T` |
| `T` | `T`, `AM` |

## 5. Zapisy historyczne i liczniki bez podwójnego zliczania

- Zakończone przypisania (`driver_assignments.active = false`) oraz zapisane przejazdy (`trips` / `trip_annotations`) **nigdy nie są kasowane ani przepisywane** po edycji kategorii kierowcy lub parametrów pojazdu.
- Każde aktywne przypisanie `(driver_id, vehicle_id)` jest w `/api/v1/drivers/summary` zliczane **dokładnie raz** w `assignments_to_check.total` (`incompatible + unverified`) oraz maksymalnie raz na każdą unikalną przyczynę w `by_reason` (`category_mismatch`, `missing_driver_categories`, `missing_vehicle_dmc`, `missing_passenger_seats`, `missing_vehicle_length`, `missing_vehicle_requirements`).
