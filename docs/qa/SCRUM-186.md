# SCRUM-186 — czytelna ewidencja i działania kierowców

Zakres: ulepszenie istniejących widoków, bez nowych uprawnień, kontraktów
backendu, danych demonstracyjnych produktu i migracji preferencji.
Gałąź bazuje na #191, który dostarcza `known_km` i soft-withdrawal.
Po merge #191 retarget PR tego zadania na main, sprawdzić diff i bieżące CI.

## Przepływy do sprawdzenia

1. Ewidencja: otworzyć zwijany wybór pojazdu klawiaturą, wyszukać auto,
   zmienić stronę i wybrać pozycję. Lista się zamyka; Escape wraca do kontrolki.
   Zmienić okres/Wczoraj, odczytać cztery podsumowania oraz pokrycie raportami.
2. Niepobrany okres bez rekordów: kreski i Brak danych, komunikat o brakującym
   imporcie. Kompletny pusty okres: rzeczywiste zero i brak przejazdów.
   Awaria odczytu: czytelny błąd i skuteczne ponowienie, bez danych innego auta.
3. Wybrać przejazd, zapisać cel, odczytać aktualny licznik braków. Szkic
   blokuje zmianę pojazdu/okresu; błąd i 409 zachowują tekst. Viewer nie zapisuje.
4. Kierowcy jako editor/admin: widoczny przycisk Dodaj kierowcę, formularz
   z walidacją; po zapisie przejść do przypisania i przypisać istniejące auto.
   Odświeżenie zachowuje osobę i relację. Akcja Pojazdy jest na liście i kafelku.
   Zakończenie przypisania zachowuje wpis w historii. Kategorie są danymi ręcznymi.
5. Viewer: nieaktywne dodawanie i jasne objaśnienie wymaganej roli, brak
   edycji/przypisywania w panelu; bezpośredni zapis API nadal odrzucany.
6. Pusty wynik kierowców: czyszczenie filtrów i akcja dodawania dla
   uprawnionego konta. Przełączanie listy/kafelków, układy, wyszukiwanie,
   paginacja i niezapisane szkice zachowują dotychczasowe działanie.
7. Desktop/mobile, motyw jasny/ciemny, klawiatura, Escape i powrót fokusu;
   brak poziomego przewijania strony. Automatyczne axe nie zastępuje
   oddzielnego sprawdzenia rzeczywistego Safari lub urządzenia.

## Automatyczne sprawdzenia

W `frontend`: `npm test`, `npm run build` oraz Playwright dla
`drivers.spec.ts`, `history.spec.ts` i `mileage.spec.ts`, desktop/mobile.
Nowe regresje pokrywają dodanie → przypisanie → reload → zakończenie relacji,
a także nieznane pokrycie i obsługę klawiatury selektora pojazdu.
Używać istniejącego `backend/tests/e2e_server.py`, izolowanego PostgreSQL
`fleet_flow_test_e2e` i syntetycznych kont; bez żywego WEBFLEET/SMTP.

Przed merge niezależny review pełnego zakresu i zielone wymagane CI.
Ręczna regresja nowych funkcji jest częścią zbiorczego QA sprintu.
Wyniki rzeczywistych wykonań, SHA i ograniczenia zapisujemy w PR/Jirze.
