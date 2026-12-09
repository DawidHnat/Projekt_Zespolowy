# SCRUM-174 — reset hasła i czytelność komunikatów

Zakres rozszerzony przez PO 7.12.2026 na całą aplikację. Bazą implementacji
jest `main` `af767ae6f35ebcded0ebbc88de6780eecdd4355e`.

## Reset hasła

| Scenariusz | Oczekiwany wynik |
| --- | --- |
| Przyjęta prośba | Panel z ikoną i potwierdzeniem bezpośrednio pod „Wyślij link”; ten sam neutralny tekst dla każdego loginu |
| Sukces → kolejna próba | Stare potwierdzenie znika już podczas żądania, a pola i ponowne wysłanie są zablokowane |
| Kolejna próba → błąd sieci | Polski błąd zamiast starego sukcesu, zachowany login, dostępne ponowienie |
| Odpowiedź 429 | Komunikat o zbyt wielu próbach; brak potwierdzenia przyjęcia prośby |
| Błąd → udane ponowienie | Błąd znika, pojawia się aktualne potwierdzenie |
| Zmieniony login lub powrót do logowania | Wynik poprzedniej operacji znika |
| Przejście do innego widoku przed odpowiedzią | Żądanie jest anulowane, spóźniona odpowiedź nie przywraca potwierdzenia |
| Klawiatura i mały ekran | Enter wysyła formularz; komunikat przewija się do widoku bez przejęcia fokusu |
| Czytnik ekranu | Potwierdzenie aktualizuje istniejący `role=status`, `aria-live=polite`, `aria-atomic=true`; błąd ma `role=alert` |

UI nie rozpoznaje istnienia konta z odpowiedzi i nie obiecuje dostarczenia
wiadomości. Przykładowe loginy w nowym teście otrzymują syntetyczną odpowiedź
API. Neutralność backendu pozostaje objęta istniejącymi przypadkami
`backend/tests/test_password_reset.py`.

## Wspólne komunikaty

`FeedbackMessage` obsługuje konta i profil, kierowców, pojazdy, przejazdy,
ewidencję, analitykę, alerty oraz ustawienia. Zachowano treści, uprawnienia,
walidację, `ErrorText`, ID zgłoszenia i akcje ponowienia.

- Tekst 14 px na nieprzezroczystej, lekko tonalnej powierzchni motywu; mała
  ikona rozróżnia błąd, sukces, ostrzeżenie i informację. Neutralny obrys ma
  równą grubość ze wszystkich stron. Brak bocznych pasków.
- Jasny/ciemny motyw oraz szkło/pełny materiał, także na kontrastowej tapecie
  i przy żółtym akcencie. Długie nazwy zawijają się od szerokości 320 px.
- Testy axe obejmują WCAG 2 A/AA i 2.1 AA. Osobna próba włącza forced-colors.
- Błędy przy polach mają 13 px. Kompaktowe statusy mapy i nagłówka zachowują
  własną geometrię. Puste stany i opisy błędów mapy mają większą czcionkę;
  długi fallback mapy można przewinąć.

## Powtórzenie

Na jednorazowej lokalnej bazie `fleet_flow_test_e2e`, zgodnie z konfiguracją
Playwright:

```bash
cd frontend
npm ci
npm test
npm run build
npx playwright test e2e/feedback-messages.spec.ts e2e/auth-errors.spec.ts \
  e2e/login-presentation.spec.ts e2e/error-reference.spec.ts
npx playwright test
```

Nowe scenariusze i widok testowy są w `frontend/e2e/feedback-messages.spec.ts`
oraz `frontend/e2e/fixtures/feedback.*`. Widok jest serwowany wyłącznie przez
lokalny serwer testowy, poza produkcyjnym buildem. Zrzuty sukcesu, błędu
i macierzy motywów zapisują się w `frontend/test-results/`.

Próby są syntetyczne. Nie wysyłają rzeczywistej poczty i nie sprawdzają
nowej wersji na VPS. Aktualny SHA, wyniki lokalne oraz link do CI zapisuje PR.
Niezależne review i QA zespołu mają własny wynik.
