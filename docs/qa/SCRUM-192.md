# SCRUM-192 — rejestr kart i chroniony PIN

Pierwszy etap SCRUM-43: rejestr, status/ważność, historia przypisań i PIN.
Importy i statystyki pozostają w SCRUM-74/75/76. Karta pojazdowa ma najwyżej
jeden aktualny pojazd; pojazd może mieć wiele kart. Kanister/Inne nie wymuszają
auta. Wewnętrzny identyfikator jest unikalny w źródle (casefold); nazwa i ostatnie
cztery cyfry mogą się powtarzać. Wygasła i nieaktywna to oddzielne informacje.
Archiwizacja kończy aktualne przypisanie, historia pozostaje. Przywrócenie nie
wznawia starej relacji. Zmiany przypisań obowiązują od chwili zapisu, bez
przepisywania dawnych okresów na podstawie obecnego auta.

API `/api/v1/fuel-cards`: lista i CRUD, `/operators`, `/{id}/assignments`,
`/{id}/access-log`, PUT/DELETE `/{id}/pin`, POST `/{id}/pin/reveal`.
Zapis kart admin/editor, odczyt viewer; PIN i jego audyt tylko admin.
Zmiany wymagają Origin, wersji i request_id; retry odtwarza potwierdzenie,
konflikt wersji daje 409. Przypisania i aktualna karta są atomowe. Filtry,
sortowanie i własna kolejność są wykonywane w SQL przed paginacją.

PIN jest osobną operacją, poza zwykłymi listami/szczegółami i wyszukiwaniem.
Używamy authenticated encryption Fernet/MultiFernet, z kontekstem ID karty
oraz źródła wewnątrz uwierzytelnionej wiadomości. Zamiana ciphertext między
kartami nie daje odczytu. MAC ponowienia PIN jest kluczowany zewnętrznym
kluczem, nigdy zwykłym SHA niskoentropijnego PIN. Audyt zawiera osobę/czas/akcję,
bez wartości i ciphertext. Odpowiedzi są no-store, ujawnienie jest osobnym POST
z kontrolą Origin/roli i limitem 10 ujawnień/minutę na administratora.

`FUEL_CARD_PIN_KEYS` jest listą JSON od 1 do 4 kluczy Fernet poza Git i bazą.
Bez niej rejestr działa, a zapis/ujawnienie PIN zwraca jawny brak konfiguracji.
Nie ma klucza domyślnego ani automatycznego generowania w produkcie. Klucze
należy generować i przekazać przez przyjęty kanał sekretów; nie zapisywać ich
w Jira/PR/logach. Stary klucz musi pozostać podczas przejścia/ponowień. Usunięcie
klucza przed ponownym zaszyfrowaniem danych uniemożliwia odczyt. Klucze mają
oddzielną, kontrolowaną kopię; nie umieszczać ich w dumpie bazy.

MOL/ORLEN: cztery cyfry, jako tekst (z zachowaniem zer). Inne sieci: obsługujemy
wyłącznie tekst cyfr 1–16; właściwy format trzeba potwierdzić u operatora.
Nie przechowujemy pełnego numeru, CVV ani haseł portali.
Źródła formatu: [MOL GOLD](https://molgroupcards.pl/documents/pl/pdf/MOL-MCG_OWU_bezgotowka_prepaid_01-01-2025.pdf),
[ORLEN FLOTA](https://flota.orlen.pl/media/t12ohche/2025_06_01_ows_flota_pl.pdf).
Biblioteka: [Fernet/MultiFernet](https://cryptography.io/en/latest/fernet/),
przypięte cryptography 51.0.0, zweryfikowane w PyPI 2.12.2026.

Migracja `0018_fuel_cards` dodaje rejestr po migracji serwisu olejowego. `0021_merge_fuel_and_oil` łączy ją z dotychczasowym schematem `0020_merge_oil_audit_full_card` w jedną głowę. Rejestr dodaje także
niezależny moduł preferencji `fuel-cards` z profilami desktop/compact. Downgrade
pustych tabel jest odwracalny; dane rejestru lub preferencji blokują stratny
rollback. Można cofnąć aplikację przy zachowaniu addytywnego schematu.
Nie omijać blokady przez kasowanie historii/PIN; odtworzenie wymaga sprawdzonej
kopii bazy oraz oddzielnego klucza. Testy PostgreSQL mają własny schemat.

Walidacja: test_fuel_cards.py, test_fuel_cards_postgres.py i kontrakt. Próbki PIN
są generowane wyłącznie w pamięci na syntetycznych rekordach. Nie zapisywać
jawnego PIN w dowodach/screenshotach/logach ani danych klientów w repo.
Niezależne review i zielone Required CI przed merge; konfiguracja produkcyjnego
klucza przez operatora jest osobnym krokiem infrastruktury po przeglądzie.
