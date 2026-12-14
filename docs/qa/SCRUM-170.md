# SCRUM-170 — viewport culling: plan odbioru

Stan: draft implementacyjny, wyniki pomiarów przeglądarkowych **NOT RUN**.
Baza: `258c97de55564a27389451964d5750305dcf4d00`. Bez żywego WEBFLEET, Mapbox API i danych klientów.

Przed/po: ten sam build i lokalny styl syntetyczny, 100/1000/10000 punktów,
viewport 1440×900 i 390×844. Zestawy: rozproszona flota, wszystkie punkty
w kadrze, punkty nakładające się, przejście przez granicę widoku. W każdym
wariancie zapisać aktywne elementy .fleet-map-marker, czas od gotowości
stylu do pierwszego użytecznego widoku, rozkład czasu klatek podczas
identycznego pan/zoom (p50/p95), wersję przeglądarki, sprzęt i SHA.

| Próba | Oczekiwany wynik | Wynik |
| --- | --- | --- |
| Rozproszona flota | Mniej aktywnych DOM poza kadrem, bez utraty punktów po zmianie kamery | NOT RUN |
| Cała flota | Fit obejmuje wszystkie dane, nie tylko widoczne znaczniki | NOT RUN |
| Wybór z listy | Kamera przywraca wybrany pojazd; podgląd i status prawidłowe | NOT RUN |
| Nakładanie i klawiatura | Osobne wybory; aktywny fokus zachowany | NOT RUN |
| Pusty stan, zmiana filtrów, odświeżenie, resize i odmontowanie | Bez starych markerów i callbacków | NOT RUN |

Testy jednostkowe obejmują matematyczny wybór kandydatów; nie zastępują
pomiarów rzeczywistego DOM i przeglądarki. PR pozostaje draft do wykonania
pełnych pomiarów, retestów i niezależnego review. Nie deklarować poprawy FPS
ani pełnego odbioru na podstawie samego CI.
