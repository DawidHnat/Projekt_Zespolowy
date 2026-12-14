# Zakupy MOL i ORLEN

Przyrost dostarcza prywatny importer operatora oraz stronicowaną historię
zakupów w szczegółach karty. Nie oblicza spalania z samych zakupów i nie
przypisuje wstecz bieżącego pojazdu karty do historycznej transakcji.

Przed uruchomieniem wymagane jest zatwierdzone wdrożenie migracji
`0027_fuel_purchases`, kopia bazy i odczyt aktualnego rejestru. Downgrade
usuwa tabelę zakupów; nie używać go jako sposobu cofania partii po imporcie.

Importer działa wyłącznie dla dostarczonych formatów MOL XLSX i ORLEN XLS
oraz transakcji z 2026 roku. Limity: 20 plików, 5 MB na plik, 20 MB łącznie,
50 000 wierszy partii. XLSX nie może zawierać formuł. Czytnik XLS nie wykonuje
formuł ani makr. Pełne numery kart nie są zachowywane w zakupach, podglądzie
ani logach; prywatne grupy identyfikuje odcisk źródła.

Podgląd sugeruje karty po operatorze, końcówce i rejestracji. Nie zapisuje
nawet jednoznacznej sugestii bez jawnego mapowania. Mapa JSON łączy `group`
z UUID karty; jawne `null` pomija grupę. Sama końcówka karty nie wystarcza do
automatycznego wyboru. Raporty mogą dotyczyć kart spoza bieżącego rejestru.

Przykład na wyłącznie syntetycznych plikach:

```bash
cd backend
python -m app.import_fuel_purchases report.xlsx --operator MOL --actor operator --preview-out /private/preview.json
python -m app.import_fuel_purchases report.xlsx --operator MOL --actor operator --mapping /private/mapping.json --preview-out /private/mapped-preview.json
python -m app.import_fuel_purchases report.xlsx --operator MOL --actor operator --mapping /private/mapping.json --commit --expected-plan HASH_Z_PODGLADU
```

ORLEN wymaga dodatkowo `--orlen-pln-gross`. Jest to jawne potwierdzenie PO
z 12.12.2026: waluta PLN i kwoty brutto. MOL zachowuje osobno `Kwota` oraz
`Kwota zafakturowana`, z nieokreśloną podstawą kwot. Nie sumować różnych
jednostek, walut ani podstaw. AdBlue i pozostałe produkty są oddzielne od paliwa.
Ujemne transakcje pozostają ujemne. Korekta istniejącego identyfikatora,
która zmienia fakty, blokuje zapis do wyjaśnienia zamiast cicho nadpisywać historię.
Powtórne i nakładające się eksporty zachowują krotność identycznych legalnych
pozycji w rachunku, a ponowienie zapisu nie tworzy duplikatów.

Zapis przechowuje odcisk pliku, numer wiersza, autora i czas importu.
POST nie jest publicznie wystawiony; zapis jest kontrolowaną operacją CLI
na koncie edytora. `GET /api/v1/fuel-cards/{card_id}/purchases` ma sesję,
ograniczenie źródła, paginację i kontrakt wygenerowanych typów frontendu.
PIN jest niezależny i nie jest wejściem tego importera.

Testy używają syntetycznego XLS, XLSX i transakcji. Obejmują kwoty MOL,
potwierdzenie ORLEN, zwroty, AdBlue, sztuki, formuły, duplikaty, wielokrotne
legalne wiersze, konflikty i mapowanie spoza źródła. Przeglądarka sprawdza
rejestr oraz historię zakupów na desktopie i telefonie, w tym błąd kolejnej
strony bez pozostawiania poprzednich wierszy.
