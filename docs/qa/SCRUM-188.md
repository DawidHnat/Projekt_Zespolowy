# SCRUM-188 — czytelność i własna kolejność pojazdów

Zakres: poprawki ewidencji, kierowców i analityki po zrzutach PO z 1.12.2026,
większa karta pojazdu i własna kolejność floty zapisywana na koncie.

Automatyczne kontrole PR obejmują testy frontend/build, backend oraz przeglądarkę
na danych syntetycznych. Nie potwierdzają odbytego ręcznego odbioru sprintu.
Review i CI poprzedzają merge; merge całego zadania do main uruchamia Gotowe
w Jira. Ręczne QA jest zbiorcze w końcówce sprintu.

Scenariusze do zbiorczego QA (Marcel):

- Jasny/ciemny motyw, tapeta miasta bez osłony, desktop i telefon: komunikaty
  kierowców, wybrany pojazd i ładowanie w ewidencji oraz puste/błędne wyniki
  analityki mają własne czytelne powierzchnie.
- Ewidencja i analityka: wybór auta z nazwą i rejestracją, wyszukiwanie, strony,
  Escape, kliknięcie poza listą. Brak nazwy nie pokazuje `????`, duplikat nazwy
  i rejestracji nie powtarza się. Niekompletna historia pozostaje jawnym brakiem.
- Kierowcy: przycisk edycji w nagłówku strony; wejście/wyjście bez skoku ekranu,
  zapis/anulowanie/reset; role i przypisania pozostają zgodne z API.
- Pojazdy: wybrać Własną kolejność, przeciągnąć uchwyt, użyć strzałek/przycisków,
  przestawić rekord przez granicę strony. Sprawdzić filtry, ponowny wybór sortowania,
  odświeżenie i drugi komputer na tym samym koncie oraz izolację innego konta.
- W dwóch sesjach zmienić preferencje: konflikt nie może cicho nadpisać nowszego
  porządku. Sprawdzić Ponów, Wczytaj i jawne Nadpisz.
- Większy dialog pojazdu: wszystkie zakładki, telefon bez wyjścia poza ekran,
  klawiatura i zamknięcie z niezapisanym szkicem kartoteki/celu przejazdu.

Limit własnego porządku: 2000 aktywnych aut. Większa flota otrzymuje komunikat
zamiast częściowo działającego przestawiania. Zdjęcie jest wspólne dla osób
z dostępem do pojazdu (API SCRUM-57/59), kolejność jest preferencją konta
w PostgreSQL. Dodanie nowego auta odświeża pełną listę ID do przestawiania;
dotychczasowe zapisane pozycje pozostają, nowe auto trafia za nimi.

Integracja etapu08 zachowuje kartotekę68, dokumenty57/59, współdzielone zdjęcie,
historię kierowców i audyt87 z etapu07. Sprawdzić te zakładki także po zmianie
kolejności i przy powrocie fokusu z większego dialogu. Dodawanie kierowcy jest
dostępne dla admin/editor poza edycją układu; w edycji widoczne jest wyjaśnienie,
że trzeba najpierw zapisać albo anulować szkic. Viewer pozostaje tylko do odczytu.
