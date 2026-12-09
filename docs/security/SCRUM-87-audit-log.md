# Wspólny dziennik zmian (SCRUM-87 / epik bezpieczeństwa SCRUM-93)

## Cel i zakres

Moduł `backend/app/modules/audit` zapewnia jeden wspólny, transakcyjny dziennik śladu audytowego (`audit_events`) dla operacji biznesowych i bezpieczeństwa w Fleet-Flow:

1. **Kartoteka pojazdu, przebieg ręczny i dokumenty (`fleet`)**:
   - utworzenie pojazdu ręcznego (`vehicle.created`), edycja kartoteki (`vehicle.updated`), archiwizacja (`vehicle.archived`), przywrócenie (`vehicle.restored`), jawne powiązanie ze źródłem WEBFLEET (`vehicle.source_linked`),
   - aktualizacja przebiegu ręcznego (`vehicle.odometer_updated`),
   - terminy i załączniki przeglądów/OC oraz zdjęcia pojazdu (`vehicle.document_dates_updated`, `vehicle.document_uploaded`, `vehicle.document_replaced`, `vehicle.document_deleted`, `vehicle.photo_updated`, `vehicle.photo_deleted`),
   - import zmian danych podstawowych z WEBFLEET (`vehicle.imported` z `actor_type = "import"`, odróżniony od ręcznych zmian użytkownika `actor_type = "user"`).
2. **Kierowcy i przypisania (`drivers`)**:
   - dodanie i edycja kartoteki kierowcy (`driver.created`, `driver.updated`),
   - rozpoczęcie i zakończenie przypisania kierowca–pojazd (`driver_assignment.created`, `driver_assignment.closed`).
3. **Ewidencja podróży (`trips`)**:
   - zapis i edycja celu, opisu oraz kierowcy w adnotacji podróży (`trip_annotation.updated`).
4. **Bezpieczeństwo kont i sesji (`auth`, rozszerzenie audytu SCRUM-93 / SCRUM-48/49)**:
   - udane i odrzucone logowanie (`auth.login_succeeded`, `auth.login_failed`),
   - wylogowanie bieżącej sesji oraz unieważnienie wszystkich sesji (`auth.logout`, `auth.sessions_revoked`),
   - zmiana hasła i potwierdzenie resetu hasła (`auth.password_changed`, `auth.password_reset_confirmed`),
   - administracja kontami i zmiana e-maila (`auth.account_created`, `auth.account_updated`, `auth.activation_sent`, `auth.account_activated`, `auth.email_change_requested`, `auth.email_changed`) z zapisem wyłącznie bezpiecznych flag i pól bez adresów e-mail i tokenów.

## Minimalizacja danych i wykluczenie sekretów (zgodność z SCRUM-94)

Zapis `changes` przechodzi przez jawną białą listę pól (`ALLOWED_FIELDS_BY_ENTITY`) oraz blokadę pól zabronionych (`FORBIDDEN_KEYS`) w `backend/app/modules/audit/service.py`:

- **Nigdy nie są zapisywane**: hasła jawne, skróty haseł (`password_hash`), tokeny sesji i resetu (`token`, `token_hash`), klucze API WEBFLEET/SMTP, kody PIN, pełne numery kart płatniczych/paliwowych (dodatkowa maska wyrażeń regularnych 13–19 cyfr), surowe współrzędne GPS (`latitude`, `longitude`, `position_address`), zewnętrzne identyfikatory dostawcy (`external_uid`), ścieżki składowania (`storage_key`) ani treść binarna załączników.
- **Dane kontaktowe kierowcy**: w dzienniku zapisywana jest wyłącznie informacja o skonfigurowaniu pola (`phone_configured`, `email_configured`), aby nie powielać prywatnych numerów telefonów i adresów e-mail w niezmiennym śladzie audytowym.
- **Identyfikator korelacji**: każde zdarzenie zapisuje zweryfikowany `correlation_id` (`^[A-Za-z0-9._-]{1,64}$` lub wygenerowany UUID hex) oraz czas UTC (`occurred_at`).

## Niezmienność (append-only), transakcyjność i kontrola dostępu

- **Jedna transakcja**: wywołanie `record_audit_event(...)` dodaje rekord do tej samej sesji SQLAlchemy co operacja biznesowa przed `session.commit()`. Wycofanie transakcji (`rollback`) wycofuje jednocześnie wpis audytowy.
- **Append-only**:
  - API udostępnia wyłącznie odczyt (`GET /api/v1/audit/events`, `GET /api/v1/audit/actors`) — brak metod `POST`, `PUT`, `PATCH` oraz `DELETE`.
  - Na poziomie bazy danych wyzwalacz `trg_audit_events_append_only` (PostgreSQL) oraz wyzwalacze `BEFORE UPDATE` / `BEFORE DELETE` (SQLite) blokują modyfikację i usuwanie wierszy przez konto aplikacji.
- **Izolacja odczytu**:
  - Zdarzenia flotowe, kierowców i podróży są filtrowane po `source_account` bieżącego konta źródłowego; odpytanie obcego `vehicle_id` zwraca `404 NOT_FOUND`.
  - Zdarzenia bezpieczeństwa (`user_account`, `user_session`) są widoczne w całości wyłącznie dla roli `admin`, a dla ról `editor` i `viewer` jedynie w zakresie ich własnego `user.id`.

## Retencja i kontrolowana procedura prawna

Tryb `append-only` dla bieżącej pracy aplikacji nie oznacza bezterminowego przechowywania danych osobowych:

- **Status polityki retencji (oczekuje na decyzję PO w `SCRUM-113`, odroczone poza S3)**: propozycja okresu **365 dni** dla zdarzeń operacyjnych i bezpieczeństwa **nie jest jeszcze zatwierdzoną polityką** — ostateczny okres, minimalny zakres danych i właściciel procedury pozostają odroczone w `SCRUM-113`. Aplikacja **nie uruchamia żadnego automatycznego usuwania** wpisów audytowych.
- **Rozdzielenie ról DB (web vs migrator vs retencja)**:
  - Migracja `0016_audit_events` (scalona z kartą 68/70 w `0019_merge_audit_and_full_card`) tworzy nieuprzywilejowaną rolę bez logowania `fleet_flow_audit_retention`, odbiera `UPDATE`/`DELETE`/`TRUNCATE` dla `PUBLIC` i zezwala wyzwalaczowi wyłącznie na `DELETE` (nigdy `UPDATE`), gdy `current_setting('fleet_flow.audit_maintenance', true) = 'allow'` **oraz** `current_user = 'fleet_flow_audit_retention'`.
  - Konto webowe aplikacji (oddzielone od konta migratora/właściciela schematu) otrzymuje wyłącznie `SELECT, INSERT` na `audit_events`: nie ma uprawnień `UPDATE`, `DELETE` ani `TRUNCATE`, nie może wyłączyć ani usunąć wyzwalacza `trg_audit_events_append_only` i nie może wykonać `SET ROLE fleet_flow_audit_retention`.
- Cofnięcie migracji (`downgrade`) blokuje tabelę `audit_events` (`ACCESS EXCLUSIVE`) i przerywa operację, jeżeli tabela zawiera zapisane wpisy (ochrona ciągłości śladu audytowego).
- **Kompatybilność wdrożenia kroczącego (rolling deploy)**: podczas krótkiego okna, gdy starsza wersja aplikacji działa na bazie po migracji `0016_audit_events`, brak zapisu nowych zdarzeń ze starej instancji nie powoduje błędów schematu (brak niekompatybilnych kluczy obcych i brak wymuszonych kolumn w tabelach domenowych).
