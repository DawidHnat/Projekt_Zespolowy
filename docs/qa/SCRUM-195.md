# SCRUM-195 — przycisk i tło logowania

Nowa prośba PO z 2.12.2026 po SCRUM-147. Ekran używa przesłanej ilustracji
„Minimalist mapa tras logistyki SaaS.png” jako lokalnego, publicznego zasobu
`frontend/public/images/login-route-map.png`. Obraz jest dekoracyjny,
przygaszony w ciemnym motywie i ukryty w trybie wysokiego kontrastu.
Nie pochodzi z osobistej tapety konta ani zewnętrznego serwera.

Dedykowany wariant `login-submit` ma jednolitą powierzchnię z tokenów
`--text` / `--surface`, 48 px wysokości, czytelną typografię i subtelny hover.
Nie dziedziczy połysku przycisku głównego w materiale szkła. Strzałka ma
niewielki ruch respektujący reduced-motion. Fokus i obramowanie pozostają
widoczne w forced-colors. Dotychczasowy dodatkowy SVG trasy usunięto,
żeby nowa ilustracja była jedynym ozdobnym motywem mapy.

Autoryzacja, sesja, formularz, etykiety, stan oczekiwania, obsługa błędu
i odzyskiwanie hasła korzystają z istniejącego kodu. Brak zmian backendu,
zależności, poświadczeń i konfiguracji serwera.

## Weryfikacja 2.12.2026

- `npm test`: 80 PASS; `npm run build`: PASS.
- Playwright: 12 PASS desktop/mobile. Cztery kombinacje jasny/ciemny
  i klasyczny/szkło, axe WCAG A/AA, fokus, brak gradientu przycisku,
  dostępność lokalnego obrazu, brak poziomego przewijania i widoczne
  pierwsze pole od 320×400 oraz 568×320, forced-colors/reduced-motion.
- Stan oczekiwania blokuje podwójny submit; błąd ponownie odblokowuje
  przycisk i czyści hasło. Formularz odzyskania zachowuje działanie
  (odpowiedź mockowana, bez wysyłania SMTP).
- Nowy przycisk loguje do rzeczywistej sesji syntetycznego backendu E2E.
- Zapisane i obejrzane podglądy komputera/telefonu z danymi publicznymi.
  Żadne rzeczywiste konto ani usługi WEBFLEET/SMTP nie były używane.

Gałąź bazuje na poprawce obrazu SCRUM-191 (#230), żeby przejść aktualny
skan bezpieczeństwa CI. Jest niezależna od zmian Serwisu i Kart paliwowych.
Po scaleniu #230 bazę należy przestawić na `main`. Wdrożenie wymaga
niezależnego review, zielonego CI i scalenia zgodnie z CONTRIBUTING.
