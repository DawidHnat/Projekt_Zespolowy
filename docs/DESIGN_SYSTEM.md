# Wygląd i moduły Fleet-Flow

## Zakupy na karcie paliwowej — SCRUM-217

Szczegóły karty pokazują stronicowaną historię zakupów obok historii przypisań.
Paliwo, AdBlue i pozostałe produkty mają etykiety, ilość i jednostkę.
Kwota źródłowa i zafakturowana są oddzielne; nieznana podstawa kwoty jest
opisana tekstem. Pusta lista oznacza brak zaimportowanych zakupów, a nie
zerowe spalanie. Błąd kolejnej strony usuwa wcześniejsze wiersze i pozwala
ponowić odczyt. Widok korzysta z powierzchni i tokenów rejestru kart.

## Import tras z plików — SCRUM-216

Ewidencja udostępnia edytorom zwijany panel importu XLSX. Pliki i podgląd są
wyłącznie w pamięci otwartego widoku. Wybór plików nie zapisuje przejazdów;
zapis wymaga podglądu bieżących dopasowań i jawnego zatwierdzenia. Zmiana
dopasowania lub pominięć unieważnia możliwość zapisu do nowego podglądu.
Poprawne dopasowania są zwinięte; nierozstrzygnięte rozwinięte. Panel korzysta
ze wspólnego VehiclePicker, komunikatów i tokenów. Błąd zachowuje wybrane
pliki, a ponowienie zapisu nie tworzy duplikatów. Niezapisana edycja ewidencji
blokuje import. Viewer korzysta z historii bez akcji zapisu.

Pierwsza implementacja (SCRUM-38) ustala wygląd dashboardu inspirowany
referencją zespołu. Przyjęto Inter, jasne tło, niebieski akcent i turkusowy
kolor statusu sukcesu. Motyw i akcent są niezależne od zawartości kafelków.

## Bieżące dane floty — SCRUM-150

`FleetRefreshButton` jest wspólny dla prawej strony paska mapy i kompaktowej
kontrolki podglądu auta. Korzysta z `button-secondary` i tokenów, bez nowego
widgetu. Oba przyciski używają jednego stanu `useSourceRefresh` w `FleetProvider`.
Próba ręcznego odczytu zachowuje wybór, filtry i formularze; po odpowiedzi
ponawiany jest odczyt cache listy, mapy, podsumowania i wybranego auta.

Odliczanie opiera się na metadanych backendu i monotonicznym zegarze przeglądarki.
Limit dotyczy także automatycznego workera i innych użytkowników. Kontrolki
pozostają fokusowalne (`aria-disabled`), żeby po kliknięciu lub Enter wyjaśnić
oczekiwanie, brak sieci lub wyłączenie źródła; guard nie wysyła wtedy POST.
Sekundy są widoczne na przycisku/badge, lecz nie są regionem live. Pojedynczy
region statusu przy mapie przekazuje krótki wynik polecenia, bez modala.
Animacja ikon respektuje ograniczenie ruchu.

`UtilizationWidget` pozostaje istniejącym modułem z rejestru. Pokazuje bieżące
podsumowanie całej floty, niezależnie od filtrów/paginacji listy: ruch, postój
oraz pozostałe (stare/nieznane statusy). Wykres korzysta z tokenów sukcesu,
ostrzeżenia i tekstu pomocniczego. Brak danych daje kreski, rzeczywiście pusta
flota liczby 0 bez procentu, a wszystkie statusy niepotwierdzone nie udają
zerowego wykorzystania. Błąd API zachowuje znany wynik z jawnym opisem cache;
awaria źródła ma osobne objaśnienie. Nie jest to analityka czasu jazdy za okres.

## Ruch i zmiana strony listy — SCRUM-225

Wspólne reguły w `app/motion.css` działają przy `prefers-reduced-motion: no-preference`.
Lista wyboru przesuwa się o 7 px w 140 ms (`--motion-quick`). Okna, listy
i panele zachowują pełne krycie tekstu od pierwszej klatki. Otwarcie okna
trwa 240 ms (`--motion-enter`). Okno przesuwa się o 16 px i rośnie z 98,5%
do pełnego rozmiaru. Nagłówek sekcji i zawartość zakładki pojazdu przesuwają
się o 8 px. Zamknięcie, Escape i zmiana fokusu działają od razu.

W profilu kierowcy podświetlenie przesuwa się między dwiema zakładkami.
Treść wchodzi z odpowiedniej strony o 14 px. Status jest widoczny przy
identyfikatorze, a pola kontaktowe łączy wspólne tło. Przy ograniczonym
ruchu podświetlenie i ikony od razu pokazują stan docelowy.
Odświeżanie wartości wewnątrz panelu nie uruchamia ponownie animacji.
W kartotece pojazdu i profilu kierowcy wysokość okna zależy od dostępnego
miejsca, dzięki czemu zakładki pozostają na miejscu podczas pobierania danych.

W „Ostatnich przejazdach” lista i numer strony odpowiadają ostatniemu wynikowi
aż do odebrania kolejnego. Przy dłuższym oczekiwaniu w miejscu zakresu pojawia
się tekst „Pobieranie…”. Strzałki zachowują fokus, a liczbę pozycji można
zmienić także w trakcie pobierania. Błąd zastępuje listę komunikatem z akcją
ponowienia. Pomyślna zmiana strony przewija listę do początku.

## Wspólne tokeny

Źródło: `frontend/src/app/tokens.css`. Używaj zmiennych CSS zamiast
wpisywania kolorów w komponentach. Motyw zmienia `data-theme` elementu
`html`, a akcent zmienia zmienne `--accent` i `--accent-on`.

| Token | Motyw jasny | Motyw ciemny | Zastosowanie |
| --- | --- | --- | --- |
| `--background` | `#f3f7fb` | `#0b121e` | tło aplikacji |
| `--surface` | `#ffffff` | `#131e2e` | karty i panel |
| `--text` | `#192a42` | `#e7eef8` | główna treść |
| `--muted` | `#596b80` | `#a1b1c6` | opisy |
| `--border` | `#e3ebf3` | `#253247` | podziały i obramowania |
| `--accent` | `#1479e8` domyślnie | kolor użytkownika | aktywne elementy |
| `--success` | `#10725f` | jaśniejszy turkus | stan poprawny |

`--accent-on` wybiera czarny lub biały tekst zgodnie z luminancją akcentu.
Nie używaj akcentu jako jedynego znaczenia błędu lub sukcesu. Status ma też
opis i ikonę. Kolor tekstu na dodatkowych tłach wymaga sprawdzenia kontrastu.

Font Inter jest dostarczany lokalnie z pakietu npm. Wielkości, odstępy,
siatka i responsywność są we wspólnych arkuszach `app/`. Promień karty
wynosi 12 px w stylu klasycznym i 18 px w stylu szkła. Kafelki układają się
w siatce 12 kolumn, poniżej 720 px szerokości kontenera w jednej.
Przyciski zachowują ten sam rozmiar i promień w obu materiałach: nawigacja
14 px, zwykłe przyciski 12 px. Materiał zmienia ich powierzchnię.
Nowy wariant komponentu dopisuj wspólnie, zamiast kopiować style do modułu.

## Ekran logowania

`AuthGate` korzysta ze wspólnego `Brand` i tokenów kolorów. Kompozycja łączy
kartę formularza z nieprzezroczystym tłem i publiczną ilustrację mapy tras
przekazaną przez PO (SCRUM-195), lokalnie w `public/images/login-route-map.png`.
Dekoracyjne tło jest przygaszone w ciemnym motywie i nie używa tapety konta
ani zdalnych obrazów. Przycisk `login-submit` ma jednolitą powierzchnię
z tokenów `--text` / `--surface`, także w materiale szkła; subtelny hover
i fokus pozostają widoczne bez połysku.
Na małych ekranach treść układa się pionowo w kolejności: znak marki, karta
logowania, opis. Pierwsze pole jest widoczne bez przewijania
(sprawdzone od 320×400 i 568×320), a na niskich ekranach karta ukrywa ozdobną
ikonę i powtórzony opis. Kolejność w DOM się nie zmienia, więc Tab prowadzi
od znaku marki prosto do pól. Treść pozostaje przewijalna przy otwartej
klawiaturze ekranowej. Przycisk odzyskiwania hasła używa `--text` na tle `--surface-muted`. Wysoki kontrast pozostawia jednolite
tło i ukrywa ilustrację; grafika nie ma animacji.

## Komunikaty — SCRUM-174

`shared/components/FeedbackMessage` jest wspólną powierzchnią błędu,
potwierdzenia, ostrzeżenia i informacji w formularzach, kartotekach, ustawieniach,
ewidencji i analityce. Treść używa `--text` na pełnej powierzchni z delikatną
domieszką tokenu stanu, także w szkle i nad tapetą; minimum 14 px i interlinia
1,6. Mała ikona na tonalnym tle rozróżnia stany. Obramowanie jest neutralne,
równe ze wszystkich stron, bez bocznych pasków. Znaczenie wynika też z tekstu,
nie wyłącznie z koloru.
Zachowuj `ErrorText` i kopiowanie ID błędu oraz istniejące akcje ponowienia.

Błędy mają `role="alert"`, pozostałe komunikaty `role="status"`. Gdy nadrzędny
region już ogłasza zmiany, użyj `announce={false}` bez zagnieżdżania regionów
live. Puste regiony przy resecie hasła i zmianie e-maila pozostają w DOM;
pojawienie się potwierdzenia jest aktualizacją istniejącego regionu.
Nie stosuj dużego panelu do każdej zmiany czasu GPS lub zapisu układu:
kompaktowe statusy zachowują geometrię mapy i nagłówka, a błędy przy polach
mają osobny tekst o rozmiarze co najmniej 13 px.

Reset hasła potwierdza przyjęcie prośby przy przycisku, z tą samą treścią dla
każdego loginu. Kolejna próba i zmiana loginu czyszczą poprzedni wynik.
Błąd nie zostawia starego potwierdzenia, zachowuje login i pozwala ponowić.
Oczekujące żądanie blokuje ponowne wysłanie i zmianę formularza; przejście
do innego widoku unieważnia jego spóźnioną odpowiedź. Komunikat przewija się
do widocznego miejsca bez przenoszenia fokusu.

## Komponenty i rejestr

- `Brand` składa wybrany przez zespół monogram FF ze strzałką i napis
  „Fleet Flow”. Jeden plik `frontend/public/brand/fleet-flow-mark.svg` służy
  jako znak w nawigacji i favicon. SVG ma przezroczyste tło, a w ciemnym
  motywie rozjaśnia najciemniejsze fragmenty. Napis korzysta z lokalnego
  Inter; `Fleet` używa `--text`, a `Flow` tokenu `--brand-wordmark`.
  Kolory marki są stałe i niezależne od personalizacji `--accent`.
  Nie dodawaj tła ani efektów szkła do samego znaku.
- `WidgetFrame` zapewnia tytuł, ikonę, obramowanie i przewijalną zawartość.
  Kontrolki edycji należą do `DashboardGrid`, nie do modułów domeny.
- `EmptyState` zapewnia spójny stan oczekiwania na dane.
- `features/dashboard/model/widget-registry.ts` łączy ID modułu, tytuł,
  ikonę, komponent i grupy modelu układu. Strona ustawień korzysta z tego samego rejestru.

Dodanie modułu:

1. Uzgodnij zakres w Jirze i utwórz komponent w odpowiednim module domeny.
2. Dodaj trwałe ID w `widget-types.ts` i definicję w `widget-registry.ts`.
3. Użyj `WidgetFrame` i wspólnych tokenów. W `widget-layout.ts` dodaj moduł
   do Pulpitu oraz domyślne rozmiary dla obu profili. W `widget-sizing.ts`
   ustal budżet minimalnej szerokości i wysokości treści. Komponent
   dostosowuje zawartość do szerokości kontenera, nie tylko okna przeglądarki.
4. Obsłuż brak danych, ładowanie i błąd, gdy moduł otrzyma API.
5. Sprawdź jasny i ciemny motyw, wybrany akcent, mały ekran i klawiaturę.

ID istniejących modułów nie zmieniaj bez migracji preferencji. Kafelki należą
do `fleet`, `trips` lub `analytics`; dashboard odpowiada za ich kompozycję.
Wywołania API korzystają ze wspólnego klienta `shared/api/client.ts`, bez sekretów
WEBFLEET w przeglądarce. Przy równoległej pracy uzgodnij zmiany rejestru
i arkusza stylów z osobą pracującą w tych samych plikach.

## Preferencje i dostępność

### Wspólny wybór dat — SCRUM-66

Pojedyncze daty wybieramy przez `shared/components/DatePicker.tsx`, oparty
na jednej zależności `flatpickr` z polską lokalizacją. Nie importuj kolejnych
motywów ani nie inicjalizuj osobnych instancji w modułach. `TripDayPicker`
łączy go z przyciskami Dzisiaj/Wczoraj w zakładce Podróże w oknie pojazdu.

Kontrakt: `value` i `onChange` przekazują datę kalendarzową `YYYY-MM-DD`
(pusty string oznacza brak), natomiast pole pokazuje `DD.MM.RRRR`.
`label` jest wymagany; opcjonalne są `id`, `minDate`, `maxDate`, `disabled`,
`required` i `allowClear`. Granice są włączające, w formacie `YYYY-MM-DD`.
Wymaganej daty nie można wyczyścić przyciskiem. Datę zmienia się wyłącznie
przez wybór z kalendarza lub istniejące skróty Dzisiaj/Wczoraj. Widoczne pole
jest przyciskiem z datą: nie przyjmuje wpisywania, wklejania ani zaznaczania
tekstu. Techniczne pole Flatpickr jest ukryte i tylko do odczytu; również
rok w nagłówku kalendarza nie przyjmuje ręcznego wpisu.
Formularz zapisuje kontrolowaną wartość stanu i sprawdza jej wymagalność,
nie parsuje tekstu widocznego przycisku. Nie konwertujemy tych dat
przez `toISOString()` ani UTC. Zakres dat, sam miesiąc i godzina wymagają
osobnego rozszerzenia kontraktu.

`date-picker.css` nadpisuje bazową geometrię Flatpickr tokenami `--surface`,
`--text`, `--muted`, `--border`, `--accent` i `--accent-soft`. Motyw i kolor
zmieniają się przez istniejące zmienne CSS, również bez ponownej inicjalizacji
kalendarza. Szkło korzysta z tych samych tokenów co reszta aplikacji;
preferencje ograniczenia przezroczystości wyłączają rozmycie.
Na komputerze kalendarz ma 280 px szerokości, a na urządzeniach z głównym
wskaźnikiem dotykowym 320 px, zawsze w granicach ekranu. Nagłówek ma parę
strzałek po prawej. Wybrany dzień ma delikatne tło i obramowanie akcentu;
fokus pola pokazuje wspólna otoczka, bez drugiej ramki na tekście.
Pozycja kalendarza jest liczona od całego pola, razem z ikoną i obramowaniem.

Tydzień zaczyna się od poniedziałku. Kliknięcie, Enter lub Spacja otwierają
kalendarz; tekst daty pozostaje nieedytowalny. Strzałka w dół przenosi fokus
na dni kalendarza; Escape zamyka kalendarz
i wraca do pola, bez zamykania nadrzędnego dialogu. Na telefonie używamy tego
samego widoku. Kalendarz jest potomkiem komponentu i korzysta z Popover API,
aby pojawiać się nad zawartością bez obcięcia w natywnym dialogu. W starszych
przeglądarkach bez tego API otwiera się w przepływie pod polem.

Instancja, zdarzenia i element kalendarza są usuwane przy odmontowaniu.
Zmiany wartości React, limitów i przycisków skrótów synchronizują się z tą
samą instancją; stan daty nie jest zapisywany w preferencjach wyglądu.

`app/preference-model.ts` waliduje `theme`, `accent`, `material`, `background`,
`visibleWidgets` i `layouts`. Zalogowane konto jest źródłem preferencji:
moduł `dashboard` zapisuje wygląd, tło, widoczność modułów oraz układ Pulpitu
i Mapy, a moduł `vehicles` zapisuje rozmiary, sortowanie, filtry i limit listy.
Brak zapisu API oznacza ustawienia domyślne; zwykłe logowanie nie odczytuje
preferencji z globalnego klucza localStorage.

Stare zapisy są dostępne do jednorazowego, świadomego importu w Ustawieniach.
Kandydat migracji jest przypisany do pierwszego konta, a import używa wersji 0
i nie może nadpisać istniejących ustawień konta. Nie pokazuj wyboru migracji
podczas logowania. Zapis API ma kontrolę wersji, konflikt z wyborem ponownego
wczytania lub jawnego nadpisania oraz komunikaty o błędzie i ponowieniu.
Nieznane ID, duplikaty i niepoprawne rozmiary są odrzucane lub ograniczane.
Ukrycie wszystkich modułów jest dozwolone; można je ponownie włączyć.

### Nawigacja i strony

`app/navigation.ts` jest rejestrem sekcji aplikacji: Pulpit, Mapa, Pojazdy, Serwis,
Ewidencja przebiegu, Kierowcy, Karty paliwowe, Alerty i Ustawienia. Nowa strona ma trwałe
ID, polski tytuł, ikonę i opis. `WorkspacePage` zapewnia wspólny pusty widok
sekcji planowanych. Logikę tych funkcji dodajemy w osobnych zadaniach.
Nawigacja pobiera oznaczenie „Planowane” z obecności `placeholder` w rejestrze;
to samo oznaczenie jest na stronie sekcji. Po implementacji usuń `placeholder`
i podłącz rzeczywisty widok. Nie zmieniaj przy tym trwałego ID sekcji.
Układ pojazdów i zdjęcia pojazdów mają różne zakresy: układ jest preferencją
konta, a zdjęcie pojazdu jest wspólne dla całej floty (SCRUM-57/59) i zapisuje
je API. Wygląd, tło, układ Mapy oraz filtry Pojazdów są preferencjami konta
i odtwarzają się na innych urządzeniach.

Rejestr stron jest niezależny od `SectionId` i grup zapisanych w preferencjach układu.
Stare grupy `fleet`, `trips`, `analytics` pozostają w modelu, aby zachować
wcześniejsze zapisy. Ich linki prowadzą odpowiednio do Mapy, Ewidencji
przebiegu i Pulpitu. Link `#dashboard` nadal otwiera Pulpit.

`FleetMapPage` korzysta ze wspólnego `DashboardGrid`, z własną grupą `map`.
Domyślnie mapa zajmuje osiem kolumn, a boczny wariant listy pojazdów cztery.
Poniżej 720 px szerokości kontenera lista przechodzi pod mapę. Rejestr
widgetów może wskazać `presentations` dla konkretnej grupy: w Mapie pojazdy
mają boczną listę i własne minimum szerokości, a na Pulpicie nadal tabelę.
Ten widok pozostaje niezależny od ukrywania kafelków na Pulpicie.
Starsze preferencje v2 otrzymują domyślną grupę `map` bez zmiany innych układów.
Mapa korzysta z Mapbox i chronionego GeoJSON API. Każdy pojazd ma osobny
znacznik HTML: zdjęcie lub ikonę samochodu, opis statusu i wyróżnienie wyboru.
Nie ma klastrów ani automatycznego grupowania. `VehicleMarkers` aktualizuje
istniejące znaczniki po trwałym ID, zachowując kamerę. Kliknięcie nakładających
się znaczników pozwala wybrać konkretny pojazd; klawiaturą każdy jest dostępny
osobno. Wybór na liście i mapie jest wspólny. Brak tokenu lub WebGL pozostawia
czytelną informację oraz działającą listę. Podczas edycji układu gesty mapy
są wyłączone, aby można było chwycić cały kafelek.

`app/components/AppSettingsPage.tsx` jest osobną stroną `#settings`, dostępną
pod kołem zębatym, także na telefonie. Kategorie Wygląd, Tło oraz Układ i moduły
korzystają ze wspólnych tokenów i komponentu `BackgroundPicker`. Motyw, materiał,
akcent i tło zmieniają się od razu. Widoczność widgetów podczas edycji Pulpitu
pozostaje jego szkicem. Edycja układu jest osobnym działaniem na Pulpicie, Mapie
i Pojazdach; przejście do ustawień zachowuje szkice w pamięci.

### Kafelki i zdjęcia pojazdów — SCRUM-45 i SCRUM-46

`VehicleCardsPage` korzysta z API i wspólnych kontrolek `FleetControls`.
Kafelki mają stały indywidualny rozmiar, minimum 280 × 420, domyślnie 320 × 440,
maksimum 720 × 720 px. Flex-wrap zmienia położenie wierszy, nie zapisane rozmiary.
`useCardResize` maluje tylko aktywny kafelek w klatkach animacji i zatwierdza
rozmiar do szkicu przy puszczeniu; cancel/lost pointer capture odrzuca gest.
Przy edycji zbiorowej reszta wybranej grupy otrzymuje rozmiar przy puszczeniu,
bez przeliczania całej galerii w każdej klatce.
Suwaki i strzałki zapewniają alternatywę dla przeciągania. CSS ogranicza szerokość
na telefonie bez nadpisywania rozmiaru użytkownika.
Narożnik zachowuje zapisany wymiar osi, której użytkownik nie zmienia.
Pionowy gest na zwężonym ekranie nie zapisuje szerokości ograniczonej przez CSS.
Ruch mniejszy niż 5 px traktujemy jako drżenie wskaźnika; celowy ruch poziomy
rozpoczyna zmianę szerokości od widocznej krawędzi kafelka.

`VehiclePreferencesProvider` udostępnia preferencje konta, zdjęcia i niezależny szkic rozmiarów.
Moduł konta `vehicles` przechowuje w backendzie układ kafelków, sortowanie,
filtry i limit strony. Odczyt oraz wersjonowany zapis są izolowane według konta
i modułu; nie nadpisują otwartego szkicu. Starszy localStorage
`fleet-flow.vehicles.v2.<user-id>` oraz `fleet-flow.list-page-size.v1.<user-id>`
są wyłącznie źródłem jawnej migracji, nie aktywną kopią układu. Zdjęcie
pojazdu nie ma lokalnej kopii: `PUT/DELETE /fleet/vehicles/{id}/photo` zapisuje
je od razu, niezależnie od Zapisz/Anuluj układu. Adres
`/photo/content?v=<photo_version>` pochodzi z listy, mapy i szczegółów
(`vehicle-photo.ts`); starsza odpowiedź nie przywraca podmienionego ani
usuniętego zdjęcia. Odmowa skanera, kwarantanna i archiwum zachowują poprzednie
zdjęcie z czytelnym komunikatem; widz ma tylko podgląd.

`vehicle-layout.ts` przechowuje domyślny rozmiar całej floty i nadpisania
poszczególnych pojazdów. Odczyt v1 zachowuje istniejące rozmiary; zapis v2
następuje dopiero po zatwierdzeniu. Operacje na szkicu są niemutowalne.
Tryb „Wszystkie pojazdy” obejmuje całą flotę, także poza stroną i filtrami,
oraz przyszłe pojazdy. Tryb „Zaznaczone” dotyczy trwałych ID, zachowuje wybór
podczas zmiany strony i filtrów. Zaznaczenia są tylko stanem edycji, nie zapisem.
Kliknięcie treści karty oraz checkbox zaznaczają; przyciski i linki zachowują
swoją funkcję. W trybie Wszystkie kliknięcie karty rozpoczyna wybór pojedynczy.
Otwarcie rozmiaru lub narożnik niezaznaczonej karty wybiera wyłącznie tę kartę;
zaznaczona karta zmienia wybraną grupę. Suwak i strzałka wyrównują jeden wymiar,
presety i narożnik oba. Dialog opisuje zakres i mieszane rozmiary.
Zapisz/Anuluj obejmują całość szkicu. Reset także wymaga zatwierdzenia.
`VehicleLayoutEditorControls` ma stały slot akcji 200 × 44 px w nagłówku
Pojazdów (SCRUM-173). Wejście w edycję zastępuje Grip przyciskami opcji,
resetu, anulowania i zapisu; nie dodaje wierszy nad galerią. Każdy przycisk
ma nazwę dostępną i podpowiedź oraz obszar dotykowy 44 × 44 px. Na telefonie
slot zajmuje własny wiersz w obu trybach. Fokus wraca bez przewijania.
Zakres, zaznaczanie widocznych i presety są w natywnym dialogu „Opcje kafelków”,
otwieranym przyciskiem w nagłówku. Escape/Gotowe zamykają tylko dialog,
pozostawiając szkic. Własny rozmiar otwiera istniejący dialog suwaków.
Zapis układu jest kolejkowany również podczas automatycznego zapisu filtrów;
blokada i opis „Zapisywanie” paska dotyczą jego własnego zatwierdzenia.
Błędy i konflikty konta pozostają widoczne na osobnej powierzchni bez
rozciągania nagłówka. Wyszukiwanie, status, archiwum i sortowanie dzielą
jeden rząd na komputerze i zawijają się na małych ekranach. Stały opis galerii
i zachowane miejsce przycisku dodawania zapobiegają przesuwaniu jej początku.

### Wspólna paginacja list — SCRUM-46

`shared/components/ListPagination` jest niezależny od domeny. Przyjmuje stronę,
limit, liczbę wyników, stan ładowania i callbacki. Pokazuje zakres i wybór
10/25/50/100, także dla pustego wyniku i jednej strony. Kontrolki są na dole
po prawej, poza przewijaną zawartością; zawijają się w małym kontenerze.
W galerii paginacja jest w zwykłym przepływie pod ostatnim rzędem kafelków,
bez przyklejania do krawędzi okna ani nakładania na pojazdy.
Ładowanie blokuje kolejne żądania z kontrolek. Zakres nie przekracza liczby
wyników. `pagination-model.ts` ogranicza wartości zgodnie z limitem API.

`FleetProvider` dzieli limit między galerią, tabelą i listą Mapy. Zmiana limitu
wraca na stronę 1. Limit jest zapisany z preferencjami konta w module
`vehicles`; dawny klucz `fleet-flow.list-page-size.v1.<user-id>` służy
wyłącznie jako kandydat do jawnej migracji lokalnych ustawień. Awaria zapisu konta jest komunikowana.
Filtrowanie i mapowanie floty pozostają niezależne od stronicowania listy.
`useWidgetMinimums` uwzględnia footer i pierwszy rekord, a dla pustej listy
mierzy komunikat zamiast rozciągniętego kontenera, aby uniknąć pętli wzrostu.
Nowe rzeczywiste listy powinny używać tego komponentu; puste sekcje planowane
nie otrzymują sztucznej paginacji.

Wspólne `shared/media` waliduje format i limity obrazu oraz koduje go ponownie
bez metadanych. Zdjęcia pojazdów mają maksymalny bok 1024 px, tła 2560 px.
Mapa, kafelki i szczegóły używają tego samego prywatnego adresu API; zdjęcia
nie trafiają do dostawcy map. Znacznik mapy dostaje `photo_version` z `/fleet/map`.
`vehicle-fallback.svg` i gradient karty zapewniają zastępczy wygląd, również po
błędzie odczytu obrazu. Nie zapisuj prawdziwych zdjęć lub pozycji klientów w repo.

### Edytowanie układu

Kwadratowy przycisk z kropkami (48 × 48 px, ikona Grip 24 px) na Pulpicie,
Mapie i Pojazdach otwiera szkic tego widoku. Nazwa „Edytuj układ” jest w
podpowiedzi oraz `aria-label`; powierzchnia korzysta ze wspólnego akcentu i materiału.
Cały kafelek można chwycić poza przyciskami, linkami i polami formularzy.
Narożnik rozciąga, a przycisk ustawień otwiera szerokość, wysokość i ukrycie
(ukrycie jest dostępne tylko na Pulpicie).
„Zapisz układ” zatwierdza szkic, „Anuluj” odrzuca kolejność, rozmiary i zmiany
widoczności wykonane podczas edycji. Wygląd (motyw, materiał, akcent, tło) działa
od razu. Reset w trybie edycji też wymaga zatwierdzenia układu.

`app/useLayoutEditor.ts` zarządza niezależnymi szkicami obu widoków.
`layout-draft.ts` tworzy szkic i zatwierdza wyłącznie wybrany widok do bieżących
preferencji. Zapis Mapy nie nadpisuje ustawień wyglądu ani szkicu Pulpitu.
`LayoutEditorControls` zastępuje przycisk edycji kontrolkami w nagłówku.
Slot ma tę samą szerokość i wysokość w obu trybach, także w mobilnym wierszu
akcji. Nie dodawaj osobnego pasa ani komunikatów w przepływie nad siatką:
wejście w edycję i zapis muszą zachować jej położenie. Informacja o profilu
ekranu pozostaje dostępna dla czytników ekranu.

Pulpit i Mapa mają osobne układy dla dużych i małych ekranów. Zmiana
na telefonie nie nadpisuje desktopu. Widoczność dotyczy kafelków Pulpitu;
ukryty kafelek zachowuje rozmiar. Tylko widoczny podzbiór jest zagęszczany,
co chroni zapisany widok przed zmianą pozycji po odświeżeniu.

Układ obsługuje `react-grid-layout` v2. Zapis używa 12 kolumn i logicznego
rzędu 18 px z przerwą 16 px, z dokładnością do połowy jednostki. Silnik
interakcji otrzymuje dwukrotnie gęstszą siatkę (24 kolumny i rząd 1 px),
co zachowuje geometrię starszych zapisów i zmniejsza skok wysokości do 17 px.
Model `widget-layout.ts` odpowiada za konwersję, walidację i kolizje.

Przy zmianie szerokości kontenera `fitLayout` dopasowuje także szerokości
kafelków w tym samym wierszu. Gdy suma nowych minimów nadal mieści się
w siatce, szerokość ponad minimum jest oddawana sąsiadom w krokach połowy
kolumny. Wysokości są obliczane dla tak dopasowanej szerokości, a kolizje
rozwiązuje silnik układu. Dopasowanie nie mutuje zapisu preferencji;
powiększenie okna przywraca zapisane proporcje. Próg menu mobilnego wynosi
760 px szerokości okna; przejście powyżej niego zamyka menu i jego osłonę.
Profil siatki nadal zależy od 720 px szerokości jej kontenera.

`useGesturePaint` grupuje odświeżanie trzymanego kafelka w klatkach animacji.
RGL v2 przechowuje pikselową pozycję w refie i memoizuje kartę według komórek
siatki; zmiana tożsamości tylko aktywnego dziecka pozwala malować również
ruch wewnątrz komórki. Pozostałe dzieci i konfiguracja siatki pozostają
stabilne, a silnik nadal obsługuje pozycję, kolizje i przewijanie przy krawędzi.
Podgląd przeciągania wyznacza obrys po zagęszczeniu układu, zgodnie z miejscem
zatwierdzanym przy puszczeniu. Sąsiednie karty animują zmianę położenia;
trzymana karta porusza się bez przejścia CSS, aby nadążać za kursorem.

`widget-sizing.ts` przechowuje budżety treści, zależne od szerokości kafelka.
`useWidgetMinimums` mierzy naturalną zawartość `.widget-content-inner`,
nagłówek, a w tabeli nagłówki kolumn i pierwszy wiersz. Kolejne wiersze
pozostają przewijalne. Mapa korzysta z minimalnej wysokości płótna z CSS.
Pomiar może podnieść minimum, również ponad zwykły limit suwaka, gdy
pierwszy rekord jest wysoki. Pusty stan też mieści się w całości.

Jeden ResizeObserver grupuje pomiary w jednej klatce animacji. Podczas
gestu pomiary są wstrzymane; ograniczenie rozmiaru zależne od szerokości
działa w silniku, a pomiar treści odświeża się po puszczeniu kafelka.
Komponenty domeny są memoizowane. Kontrolki zajmują miejsce w nagłówku,
bez osobnego pasa zmniejszającego treść. Nie dodawaj zależności od
kontrolera edytora w komponentach domeny.

Uchwyt obsługuje strzałki (przesunięcie), Shift + strzałki (rozmiar) i Enter
(ustawienia). Ustawienia mają także suwaki, presety i przyciski kierunku.
Ruch ogłaszany jest przez region statusu. Dialogi używają natywnego fokusu
modalnego i Escape. `prefers-reduced-motion` wyłącza animację kafelków.

### Tło przestrzeni

Tło jest niezależne od `solid` / `glass`; karty w klasycznym materiale
pozostają nieprzezroczyste. `DashboardBackground` renderuje jedną nieruchomą,
dekoracyjną warstwę pod aplikacją, bez animacji i bez ingerencji w widgety.
`backgrounds.css` odpowiada za osłonę zgodną z motywem, rozmycie, kadrowanie
`cover` i czytelne powierzchnie nagłówka i etykiety wskaźników.
Nie stosuj efektów tła do zawartości kafelków. Tryby zwiększonego kontrastu,
forced-colors i ograniczenia przezroczystości wyłączają dekorację.
Przy własnym tle powierzchnie nawigacji i panelu szkła mają 90% wypełnienia,
a opisy używają tokenu `--wallpaper-muted` (`#53657a` w jasnym,
`#a1b1c6` w ciemnym), aby zachować czytelność również przy 0% osłony zdjęcia.

`background-model.ts` definiuje galerię, domyślne ustawienia i walidację
zakresów. Nowe preferencje mieszczą się w zapisie v2; starsze zapisy
otrzymują domyślne tło, zachowując układ. Nie przyjmuj adresów obrazów
z localStorage. Galeria korzysta z lokalnych zdjęć i gradientów CSS;
pochodzenie i prompty są w `frontend/public/backgrounds/README.md`.

`background-image.ts` dekoduje plik JPG/PNG/WebP, ogranicza rozmiar do 10 MB,
40 megapikseli i 2560 px na dłuższym boku. Canvas zapisuje nowy obraz WebP bez
metadanych oryginału. Blob własnego tła jest wysyłany do chronionego API i
trwale przechowywany per konto w PostgreSQL (maks. 8 MB); ustawienie konta
przechowuje UUID obrazu. `GET`, `PUT` i `DELETE /api/v1/preferences/background/{id}`
wymagają sesji, a zapis/usunięcie sprawdza Origin. Oryginalna nazwa pliku nie
jest wysyłana. Lokalny wpis IndexedDB pozostaje wyłącznie źródłem do jawnego
importu starej tapety.

`useBackgroundImage` zarządza odtworzeniem, przygotowaniem i usunięciem
obrazu; `BackgroundPicker` odpowiada za wybór i kontrolki. Błąd dekodowania
lub zapisu nie usuwa wcześniejszego zdjęcia ani nie udaje synchronizacji.
URL obiektowy jest zwalniany po zmianie obrazu lub odmontowaniu. Brak blobu
pozostawia czytelny stan błędu i możliwość ponownego dodania obrazu. Reset
zmienia preferencję; przycisk usuwania osobno kasuje zapisany blob.

### Granice przewijania — SCRUM-149

Na granicach przewijania tło, powłoka i nieruchome elementy nie mogą się
rozciągać ani odskakiwać. Zasady są w `styles.css` i `glass.css`:

- `html` ma kolor `--background`, `overscroll-behavior-y: none` (bez gumki
  i bez pull-to-refresh w Chrome na Androidzie) oraz `scrollbar-gutter: stable`.
  Poziomy gest wstecz przeglądarki pozostaje dostępny.
- Dekoracja szkła leży na nieruchomej warstwie `body::before`. Nie używaj
  `background-attachment: fixed`: WebKit na iOS go ignoruje, a tło rozciąga się
  wtedy z dokumentem.
- Otwarty modalny `dialog` blokuje przewijanie strony (`html:has(dialog:modal)`).
  Stały margines paska przewijania sprawia, że powłoka się nie przesuwa,
  a pozycja czytania wraca po zamknięciu dialogu.
- Każda reguła z `overflow: auto|scroll` jawnie deklaruje `overscroll-behavior`
  (sprawdza to `tests/scroll-boundaries.test.mjs`). `contain` stosuj tylko do
  ograniczonych list, dialogów i popoverów: listy pojazdów w kafelku i na
  mapie, treści dialogów, kalendarza i podglądów mapy. Ramy kafelków
  (`.widget-content`), boczna nawigacja i karty dopasowane do treści mają `auto`.
  Chromium stosuje `contain` także wtedy, gdy nic się nie przelewa, więc strona
  nie przewijałaby się kółkiem nad takim kafelkiem. Tabele na pełną wysokość
  strony mają tylko `overscroll-behavior-x: contain`.
- Nowy przewijany kontener ma być mniejszy od ekranu telefonu, żeby obok niego
  zawsze dało się przewinąć stronę.

### Szkło i czytelność

`data-material` przełącza `glass` / `solid`. Arkusz `app/glass.css` stosuje
przezroczystość i blur głównie w nawigacji, nagłówku i panelach. Połysk,
jasne krawędzie i delikatny cień obejmują też aktywną nawigację, przyciski
i kolorowe ikony. Karty mają
mocne tło, żeby dane pozostały czytelne. To efekt CSS inspirowany materiałami
Apple; nie implementacja natywnego Liquid Glass.

Brak obsługi backdrop-filter, ograniczenie przezroczystości, zwiększony
kontrast lub forced-colors przywracają pełne tło. Nie dodawaj kolejnych
warstw blur ani ciągłej animacji szkła. Kierunek projektu opiera się na
[wytycznych materiałów Apple](https://developer.apple.com/design/human-interface-guidelines/materials).

Motyw systemowy korzysta z
[`prefers-color-scheme`](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-color-scheme)
i reaguje na jego zmianę. Właściwość
[`color-scheme`](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/color-scheme)
dopasowuje natywne kontrolki do wybranego motywu.

Przyciski mają nazwy, elementy interaktywne widoczny fokus, dialogi rozmiaru i zdjęcia używają
natywnego `dialog` z obsługą Escape i ograniczeniem fokusu. Zachowuj
`prefers-reduced-motion` i opisy tekstowe przy ikonach. Po zmianie modelu
wykonaj `npm test`; testy sprawdzają migrację, granice układu, kolizje i
zapis z ukrytymi modułami. Po zmianie UI wykonaj build i sprawdzenie
przeglądarki na dużym i małym ekranie.

### Identyfikator błędu — SCRUM-115

Tekst błędu z API pokazujemy przez `ErrorText` wewnątrz istniejącego
`role="alert"`. Dla błędu serwera komponent dodaje ID zgłoszenia i przycisk
„Kopiuj ID”; brak lub niepoprawny ID zostawia sam tekst. Ekran z własnym
tekstem błędu dołącza ID przez `withErrorReference(tekst, błąd)`, bez adresów,
treści odpowiedzi i danych klienta. Gdy przeglądarka odmówi kopiowania, ID jest
zaznaczane do ręcznego skopiowania. Przycisk zachowuje fokus przy odświeżaniu.

### Dokumenty, kierowcy i historia w karcie pojazdu — SCRUM-57/59/87/88

Karta pojazdu ma jedną parę dat badania i OC: zakładka Przegląd (UI #223) i pola
karty zapisują te same pola z tą samą `card_version`. Zakładka Kierowca pokazuje
bieżące i zakończone przypisania z `GET /fleet/vehicles/{id}/assignments`, także
dla karty archiwalnej i przywróconej z `source_active=false`. Historia zmian
(pojazd i dziennik globalny) pokazuje wynik tylko dla bieżącego pojazdu, filtra
i strony; błąd odczytu ma ID zgłoszenia i przycisk ponowienia.

### Kafelek pojazdu i wybór kierowcy — SCRUM-68/70/85

Poza edycją układu kliknięcie treści kafelka otwiera pełny profil pojazdu;
z klawiatury robi to przycisk z nazwą pojazdu. Mapa i zdjęcie zostają osobnymi
akcjami, a przyciski, linki i pola nie otwierają profilu. Fokus wraca do nazwy.
`DriverPicker` zastępuje listy pierwszych 100 kierowców: wyszukiwanie, strony,
błąd z ponowieniem i wybór „Brak kierowcy”. Obecny wybór (także nieaktywny lub
historyczny kierowca) pozostaje widoczny i zmienia się tylko po świadomym wyborze.

### Panel pojazdu i wybór dnia

`VehicleDetailsDialog` korzysta z natywnego `dialog` i wspólnej powierzchni
dialogów. Jest montowany raz w aplikacji, poza siatką i przewijanymi kartami.
`FleetProvider.select` wybiera pozycję i pokazuje niemodalny `VehicleMapPreview`.
`inspect` otwiera większy panel dopiero po kliknięciu Szczegóły.
Ładowanie innego pojazdu nie pokazuje danych poprzednika.
Zamknięcie zachowuje zaznaczenie na mapie, ale ponowne otwarcie zaczyna od
zakładki Pojazd. Zmiana filtrów zamyka panel.

Podgląd używa wspólnego zdjęcia, statusu i materiału. Model `vehicle-preview.ts`
obsługuje brak marki/modelu/adresu i nie pokazuje starej ani niepoprawnej
prędkości jako bieżącej. Opcjonalne `make`, `model`, `position_address` są
przygotowaniem frontendu do kolejnego przyrostu API, nie zmianą backendu.
Adres należy do pozycji pomiaru; bez poprawnego GPS nie jest prezentowany
jako lokalizacja pojazdu. Kliknięcie tła mapy usuwa wybór; Escape w karcie
i krzyżyk zamykają ją z przywróceniem fokusu do mapy. Po otwarciu karty
fokus umożliwia przejście Tab do zamknięcia i Szczegółów. Odświeżenie danych
tego samego pojazdu nie przenosi fokusu ponownie.

Karta jest w lewym dolnym rogu mapy, nad atrybucją. Zapytanie kontenerowe dla
niskiej mapy zmniejsza odstępy i czasowo ukrywa licznik/Cała flota, aby nie
nakładały się na podgląd. Długi tekst pozostaje dostępny przez przewijanie.
W edycji układu podgląd jest ukryty, aby nie blokował chwytania mapy.
Przy przybliżeniu kamera zostawia wybrany znacznik obok karty na szerokiej
mapie lub nad nią na wąskiej.

Kartoteka w zakładce Pojazd pokazuje zapisane pola i brakujące wartości w
responsywnej siatce. Po konflikcie edycji formularz zachowuje wpisane pola;
wczytanie aktualnej wersji uzupełnia pola spoza szkicu. Zmianę użytkownik
ponownie zapisuje po sprawdzeniu uzupełnionego formularza.

Zakładki mają powiązane `tab`/`tabpanel`, jeden element w kolejności Tab,
obsługę strzałek, Home i End. Nagłówek używa wspólnego `VehiclePhoto` i tokenów
statusu. Na telefonie ikony są nad etykietami, a kontrolki dnia zawijają się
bez poziomego przewijania. Zachowuj wspólne kolory motywu, materiał i fokus.

Na pulpicie „Ostatnie przejazdy” pokazują po jednym ostatnim przejeździe
aktywnego pojazdu z historią, niezależnie od daty. Wiersz zawiera pojazd,
datę, znaną godzinę startu, trasę i dystans. Lista przewija się wewnątrz kafelka.
Wspólny `ListPagination` pozostaje widoczny pod nią. `TripDayPicker` służy
do przeglądania wybranego dnia w zakładce Podróże.
Model `trip-day.ts` obsługuje dni kalendarzowe w Europe/Warsaw, a `useTripDay`
odświeża wybory Dzisiaj/Wczoraj po polskiej północy i powrocie do karty.
Podczas niezapisanej edycji celu/opisu dzień pozostaje zatrzymany, również
po północy i wznowieniu sieci. Po zapisaniu lub anulowaniu szkicu wybór
względny ponownie podąża za aktualną datą; nie odmontowuje formularza w trakcie pracy.
Natywne pole daty ma opis i ograniczenie do dzisiaj. Puste stany pozostają
jednoznaczne do czasu podłączenia rzeczywistej historii; nie pokazuj
przykładowych tras jako danych floty.

### Terminy i skany pojazdu — SCRUM-59

Zakładka „Przegląd” w szczegółach pojazdu (`VehicleDocuments`) pokazuje sekcje
Badanie techniczne i Polisa. Terminy są dniami kalendarzowymi porównywanymi jako
tekst i zapisywanymi przez `/documents/dates`, w tych samych polach i wersji co
kartoteka. Limity pochodzą z API; przeglądarka sprawdza tylko rozszerzenie, typ,
rozmiar i nazwę, a o treści decyduje serwer. Plik bez pozytywnej kontroli nie ma
przycisku pobierania. Zastąpienie i usunięcie wymagają potwierdzenia, a nieudana
podmiana zachowuje poprzedni dokument. Skany nie trafiają do pamięci przeglądarki
ani pod publiczny adres. Wspólne zdjęcie pojazdu nie należy do tego przyrostu.

### Naprawy, opony i koszty — SCRUM-92

Zakładka „Przegląd” karty pojazdu ma pod terminami badania i OC sekcję
`.maintenance-history`: filtry roku, miesiąca i kategorii oraz „Pokaż archiwum”,
podsumowanie kosztów osobno dla każdej waluty (bez przeliczania; wpisy bez kwoty
są nazwane, a nie liczone jako zero) i, dla całego roku, tabelę miesięcy. Wpis ma
etykietę kategorii, datę, przebieg, opis, warsztat, kwotę i dokumenty ze wspólnego
mechanizmu plików SCRUM-57/59. Wymiana oleju potwierdzona w Serwisie ma jeden
powiązany wpis „Wymiana oleju” (akcent `--accent-soft`): jej data i przebieg są
tylko do odczytu, a koszt i faktura dochodzą tutaj. Korekta i archiwizacja z
powodem zostają w historii zmian; viewer ma widok tylko do odczytu.

### Kontrast i fokus panelu (SCRUM-107)

Stopka wersji oraz opisy fallbacku mapy używają `--wallpaper-muted`, aby zachować
kontrast nad jasnym tłem. Panel pojazdu stosuje ten sam token dla opisów nad szkłem.
W ewidencji, karcie pojazdu i profilu kierowcy aktywna zakładka ma pełne tło
`--selection-fill`, tekst `--selection-text` i większą grubość pisma.
Do zaznaczania wierszy używamy delikatnego tła i ikony lub etykiety.
Unikamy kresek pod zakładkami i na brzegu wierszy. Fokus klawiatury
ma osobny obrys. Jasny motyw używa ciemniejszych tokenów tekstowych: muted #596b80, success #10725f, warning #8f570b oraz danger #b83e57.
Dialog zawija Tab/Shift+Tab między widocznymi kontrolkami, a Escape zachowuje
potwierdzenie niezapisanego szkicu i przywraca fokus do otwarcia.

### Centrum terminów OC i badań — SCRUM-69

Na stronie Alerty nad alertami dystansu jest wspólna kolejka spraw z dat kartoteki
pojazdu (jedno źródło: SCRUM-57/58). Sprawa to cykl pojazd + rodzaj + termin, więc
kolejne przeliczenia nie tworzą duplikatów. Progi PO (09.12.2026): pilne — badanie
7 dni, OC 14 dni; ostrzeżenie od 30 dni; „dzisiaj” różni się od „po terminie”
(daty kalendarzowe Europe/Warsaw). Wspólne stany: Aktywny, Do zrobienia, Wykonany,
Zamknięty. „Wykonane” bez zmiany daty i „Zamknij” wymagają powodu; sprawa zachowuje
informację o zaległości. „Zmień termin” zapisuje to samo pole co kartoteka (`card_version`);
przesunięcie poza okno rozwiązuje sprawę z nową datą, odmowa lub konflikt nie ukrywa alertu.
Odczyt jest prywatny i nie rozwiązuje sprawy. Kafelki Otwarte, Pilne, Po terminie,
Do zrobienia i Najpilniejsze można ukryć (moduł konta `alerts`); pierścień przełącza
Pilność/Typ, a liczniki obejmują cały filtrowany zakres, nie stronę. Brak daty w karcie
jest osobnym, jawnym komunikatem. Kliknięcie nazwy pojazdu otwiera kartę na zakładce Przegląd.
Nowe sprawy trafiają do kolejki e-mail SCRUM-73 jako `document_expiry`.

### Alerty dziennego dystansu — SCRUM-32

`AlertsPage` podłącza rzeczywistą listę i reguły; `alerts` nie ma już
`placeholder` ani oznaczenia Planowane. `AlertRows` rozróżnia odczyt tekstem,
nie samym kolorem. Formularz reguły i wybór pojazdu korzystają ze wspólnych
przycisków, tokenów i ListPagination, także wewnątrz formularza (type=button).
Widget `activity` pokazuje liczbę otwartych spraw OC i badań oraz do dziesięciu
najpilniejszych terminów. Poniżej pokazuje liczbę nieprzeczytanych alertów
dystansu i do trzech ostatnich z nich, jeśli istnieją. Link „Wszystkie alerty”
pozostaje widoczny podczas przewijania. Identyfikatory kafelków się nie zmieniają.

### Układ stron roboczych — SCRUM-224

Serwis, Ewidencja przebiegu, Karty paliwowe, Analityka i Alerty mają jeden
nagłówek `h1` w górnym pasku. Odstępy, filtry i grupy wskaźników współdzielą
style z `operations.css`. Na telefonie tytuł zostawia miejsce na wyszukiwarkę,
a dodatkowe filtry alertów można rozwinąć. W Serwisie wiersz pokazuje obie
granice wymiany, a szczegóły odczytu i interwału są rozwijane. Ewidencja
łączy nazwę auta, wskaźniki i pokrycie danych w jednym panelu. W Analityce
wypełnienie pierścienia obok liczby pokazuje stosunek wybranej miary
do maksimum w porównywanej grupie. Brak danych pomija pierścień.

SCRUM-52 dodaje liczbę i podgląd wielu kierowców do istniejących kafelków oraz
tabeli floty. Etykieta „N kierowców” nie wybiera arbitralnej osoby. Pełna
kartoteka jest podłączona w SCRUM-53; nawigacja nie oznacza już jej jako Planowane.


### Ręczna kartoteka kierowców — SCRUM-53

SCRUM-186 utrzymuje główne dodawanie kierowcy nad konfigurowalnymi modułami.
Konto viewer widzi nieaktywną akcję i wyjaśnienie wymaganej roli;
nie zmieniamy uprawnień. Lista i kafelki mają bezpośrednią akcję Pojazdy,
a zapisany profil prowadzi do przypisania z zachowaniem historii i wersji.
Pusty wynik oferuje wyczyszczenie filtrów oraz dodawanie dla uprawnionego konta.

`DriversPage` używa API SCRUM-52 przez wspólny klient i POST search z kontaktem w body.
Cztery moduły mają trwałe ID `driver-active`, `driver-unassigned`, `driver-missing`,
`driver-checks` w rejestrze oraz osobną grupę `drivers`. Nie są automatycznie
dodawane do Pulpitu. Agregaty opisują cały wynik wspólnych filtrów; niewdrożona
ocena kategorii pokazuje kreskę i opis, bez udawanego zera.

Lista i kafelki otwierają ten sam natywny dialog boczny z formularzem oraz
paginowaną historią. Pierwszy pojazd i +N oznaczają rzeczywistą liczbę
pozostałych aut; +19 prowadzi do pełnej listy 20. Wspólny `VehiclePicker`
służy przypisaniom i regułom alertów. Kontakt ma linki tel/mailto, bez wysyłki.
Błędy pól nie zmieniają ich nazw dostępności; 409 zachowuje szkic.

Klucz `fleet-flow.drivers.v1.<user-id>` przechowuje tylko prezentację, geometrię,
rozmiary i porządek UUID (do 2000, pozostałe stabilnie A–Z). Nie zapisuje kontaktów,
wyszukiwanych fraz ani formularzy. Zapisz/Anuluj/Reset dotyczą osobnego szkicu,
także ukrytych modułów. Własny porządek jest oddzielny od sortowania A–Z;
paginacja porządkuje wynik na serwerze. Geometria innych stron pozostaje.
Rozmiary korzystają ze wspólnego `shared/model/card-layout` i hooka
`shared/hooks/useCardResize`; stare ścieżki floty re-eksportują te same funkcje.
Suwak i strzałki są alternatywą dla przeciągania; różne rozmiary są opisane.
Dialog chroni niezapisany formularz/wybór auta przy zamknięciu, a Escape
i powrót fokusu są objęte E2E. Odbiór Safari i niezależny QA należą do SCRUM-54.

### Wiersz ewidencji — SCRUM-81

`trips/model/mileage-row.ts` formatuje wiersz ewidencji: `rowDay` (data kalendarzowa
`YYYY-MM-DD` bez przesunięcia strefy albo znacznik czasu jako dzień Europe/Warsaw,
polski skrót dnia tygodnia, `weekend`), `formatDistance` („Brak dystansu”, nigdy
„0 km” dla braku) i `missingDetails` („Brak celu”, „Brak kierowcy”, braki mogą się
nakładać). Sobota i niedziela mają tekstową etykietę `.mileage-weekend` w tonie
`--warning` — to oznaczenie, nie błąd; kolor nie jest jedyną informacją. SCRUM-71
używa tych samych helperów w nowym wierszu ewidencji.

### Ewidencja przebiegu — SCRUM-186

Filtry są jednym kompaktowym panelem: zwijany VehiclePicker z wyszukiwaniem
i paginacją, wspólny DatePicker i skrót Wczoraj. Wybór zamyka listę pojazdów,
Escape wraca do przycisku, a niezapisany szkic blokuje zmianę zakresu/pojazdu.
Pozostałe zastosowania VehiclePicker zachowują dotychczasowy wariant listy.

Cztery podsumowania korzystają z istniejących powierzchni, tokenów i ikon:
przejazdy, suma znanych kilometrów, brak celu i brak dystansu. Przy niepobranym
okresie bez rekordów liczniki pokazują kreskę, a dystans Brak danych.
Pokrycie importem ma osobny opis. Lista pokazuje datę, dostępny początek/koniec,
cel, braki oraz dystans; wybór otwiera istniejący edytor celu/opisu obok na
dużym ekranie i poniżej na telefonie. Nie dodajemy fikcyjnych tras ani śladu.
To widok strony, bez nowych identyfikatorów widgetów lub migracji układów.

SCRUM-212 dodaje nad filtrami panel historii z raportów WEBFLEET, widoczny
wyłącznie przy zapisanych przejazdach plikowych. Korzysta z powierzchni
`widget`, wspólnych przycisków i tokenów. Licznik pochodzi z API; wybór pojazdu
(także archiwalnego) lub ostatniego dostępnego okresu otwiera rzeczywisty
miesiąc danych. Niezapisany szkic blokuje oba wybory. Pokrycie XLSX jest
opisane osobno jako częściowe, bez sugerowania dostępności GPS lub postojów.

### Edycja w wierszu przejazdu — SCRUM-226

W zakładce „Okres pojazdu” data, trasa i dystans pozostają widoczne podczas
edycji. Kliknięcie celu, opisu lub kierowcy otwiera odpowiednie pole w tym
samym wierszu. Kliknięcie trasy rozpoczyna edycję celu. Escape zamyka najpierw
otwarty wybór kierowcy, a w formularzu anuluje edycję. Na mniejszej szerokości
etykiety przechodzą do komórek pod trasą. Osoba z dostępem tylko do odczytu
widzi pełną treść bez przycisków edycji.

### Ewidencja miesiąca — SCRUM-71

Ekran Ewidencji ma przełącznik `role="tablist"`: „Okres pojazdu” (domyślny,
SCRUM-62/186 bez zmian) i „Miesiąc (wszystkie pojazdy)”. Widok miesiąca używa tych
samych powierzchni `.mileage-*`: filtrów (miesiąc, rok, wyszukiwanie, sortowanie,
opcjonalny VehiclePicker, „Pokaż tylko wyłączone”), czterech kafelków (Trasy, Suma
kompletnych km, Brak kierowcy, Brak celu) i listy `.ledger-row` z helperami
SCRUM-81. Odznaki `.ledger-badge` mówią tekstem: Ręczny, Skorygowany, Wyłączony
z powodem i nazwane braki w tonie `--warning`. Suma obejmuje tylko kompletne wpisy;
braków nie zastępujemy zerami. Link „Wskazówki” prowadzi do Google Maps między
zapisanymi miejscami i ma opis, że nie jest rzeczywistym śladem; bez obu miejsc
linku nie ma. Edytor wpisu stoi obok listy (pod nią na telefonie); dla WEBFLEET
data, godziny i pojazd są tylko do odczytu, a pod polami widać wartości źródła.
Wyłączenie wymaga powodu i jest odwracalne. To widok strony, bez nowych widgetów.

### Kolejność tras i ciągłość — SCRUM-72

Kolejność jest wspólna dla pojazdu i miesiąca, zapisana po trwałych ID; na start
chronologiczna. Przesuwanie działa tylko dla edytora, przy wybranym pojeździe,
sortowaniu „Kolejność” i widoku aktywnych wpisów; w innych przypadkach nagłówek
listy mówi dlaczego. Przeciąganie ma zawsze alternatywę klawiaturową: przyciski
„Wyżej”/„Niżej” z pełną nazwą wpisu w `aria-label`. Miejsce upuszczenia pokazuje
linia w kolorze `--accent`. Niespójność z poprzednią trasą (czas lub miejsce) to
odznaka i opis w tonie `--danger`; brak danych do porównania to neutralne
„Ciągłość do sprawdzenia”, nigdy fałszywe „OK”. Reguła miejsc (wielkość liter,
akcenty spacji, interpunkcja) jest tymczasowa do decyzji PO.

### Czytelne przestrzenie i kolejność floty — SCRUM-188

Komunikaty poza widgetami korzystają z `workspace-message` i pełnej powierzchni
`--surface`. Nagłówek wybranego auta w ewidencji jest kartą, a etykiety edytora
kierowców mieszczą się wewnątrz panelu. Edytor kierowców trafia do stałego
miejsca w `.page-heading`; przełączenie jego akcji nie zmienia wysokości nagłówka.

Ewidencja i analityka używają zwartego `VehiclePicker`: wyszukiwanie, wiersze
z ikoną i nazwą/rejestracją oraz mała nawigacja stron. Rejestracja zastępuje
nienadającą się do prezentacji nazwę źródła (np. `????`); nie zmieniamy danych
źródłowych. Escape zamyka wybór i przywraca fokus, kliknięcie poza nim zamyka listę.

Dialog pojazdu ma do 1120 px szerokości, większe zdjęcie i siatkę pól; na telefonie
pozostaje w granicach widoku. Analityka ma zwarty panel wyboru i dat, karty miar,
tabelę porównania oraz osobne czytelne stany oczekiwania/błędu/braku wyboru.
Pod miarami rozwijany blok „Jak liczymy wskaźniki” definiuje dystans, przejazdy,
dni z przejazdem i raporty (SCRUM-61); brak raportu opisujemy jako brak danych,
nie zerowe wykorzystanie. Wydatki pokazujemy na podstawie raportów zakupów.
Pięć zakładek karty (z historią zmian) pozostaje w jednym wierszu, bez
przenoszenia ostatniej pod pozostałe. Współdzielone zdjęcie i stan skanów
pozostają niezależne od preferencji kolejności/rozmiaru. Informacja o blokadzie
dodawania kierowcy podczas edycji jest stale w panelu, więc nie zmienia jego
wysokości po rozpoczęciu edycji.
Pełna karta ma nieprzezroczystą powierzchnię `--surface` w obu materiałach,
również w WebKit. Reguła ma wyższy priorytet niż szkło zwykłych dialogów;
tekst listy za kartą nie może przebijać przez jej nagłówek i treść.

`vehicles.order` jest opcjonalną tablicą do 2000 unikatowych UUID w istniejących
preferencjach konta z kontrolą wersji. Brak pola w starszym zapisie oznacza pusty
porządek. `sort=custom` stosuje tę kolejność na serwerze przed paginacją.
`GET /fleet/vehicle-order` zwraca pełny porządek aktywnych ID z bieżącego źródła;
nowe auta trafiają po zapisanych, stabilnie A–Z. Usunięte auta nie pojawiają się.
Po zmianie liczby wyników odświeżamy pełny porządek ID, aby nowo dodany pojazd
można było przestawić od razu bez przełączania sortowania lub przeładowania.

W sortowaniu „Własna kolejność” uchwyt na kafelku obsługuje przeciąganie wskaźnikiem
(także dotykiem) i strzałki klawiatury; przyciski Wcześniej/Później działają również
między stronami. Zmiany zapisują się automatycznie na koncie. Pozostałe sortowania
zachowują własny porządek. Podczas edycji rozmiarów zmiana kolejności jest wyłączona.
Błąd lub konflikt zapisu jest widoczny przez wspólny `AccountPreferenceNotice`.

## Wyniki wyszukiwania kart — SCRUM-223

Wyszukiwarka w nagłówku pokazuje nazwę karty, operatora i zamaskowaną
końcówkę lub informację o jej braku. Przy identycznych opisach dodaje
skrót ID rekordu. Kliknięcie i Enter otwierają istniejące okno szczegółów
w rejestrze, także dla karty spoza aktualnej strony listy. Wynik wyszukiwania
nie zawiera PIN-u ani identyfikatora wpisanego przez użytkownika.

## Rejestr kart paliwowych — SCRUM-193

Osobna sekcja nawigacji używa `WidgetFrame`, `ListPagination`, `DatePicker`
i wspólnego `VehiclePicker`. `FuelCardPreview` otrzymuje wyłącznie jawne pola
podglądu; panel PIN jest osobny i nie przekazuje sekretu do kart ani układu.
Rejestr ma własne preferencje konta (`fuel-cards`), niezależne od Pulpitu
oraz Pojazdów, z profilami desktop/compact. Kafelki mają trzy rozmiary;
jeden rozmiar dotyczy całego profilu. Lista korzysta z tego samego ustawienia.

## Karty, tankowania i terminy — SCRUM-227

Rejestr używa `LayoutEditorControls`. W trybie edycji uchwyt zajmuje miejsce
akcji w wierszu. Przeciąganie myszą działa na całej karcie, dotykiem na uchwycie.
Strzałki przenoszą kartę o jedno miejsce. Kolejność zmienia się po upuszczeniu.
Opcje rozmiaru, widoku i kolumn otwierają się w dialogu. Zapis dotyczy profilu
urządzenia, z zachowaniem wersjonowania ustawień konta. Edytor karty korzysta
ze zwijanego wyboru pojazdu i stopki dostępnej przy przewijaniu pól.

Analityka pokazuje zakupy paliwa dla każdego pojazdu i dla całego wyboru.
Liczy się czas zakupu w Polsce oraz przypisanie karty obowiązujące w tej chwili.
Dodatnie pozycje paliwowe tej samej karty z identycznym czasem tworzą jedno
tankowanie. Litry i kwoty źródłowe obejmują korekty. Kwoty o różnych walutach
lub podstawach są osobno. Brak przypisanych pozycji daje „Brak danych”.
W Alertach szerokość treści jest ograniczona do 1160 px. Na dużym ekranie
termin ma własną kolumnę między danymi pojazdu a akcjami.

## Edycja układu i status zapisu — SCRUM-201

Pulpit, Mapa, Kierowcy i Pojazdy korzystają z `LayoutEditorControls`.
Zapis i anulowanie mają widoczne etykiety; opcje kafelków Pojazdów używają
wariantu z suwakiem, a wybór widgetów Pulpitu wariantu z plusem. Zachowujemy
wspólny rozmiar i miejsce na kontrolki, także przed rozpoczęciem edycji.

Status preferencji jest niewielkim panelem przy dolnej krawędzi okna,
renderowanym poza kontenerami szkła. Pełne tło `--surface`, tekst `--text`,
ikona i opis zapewniają czytelność bez bocznych pasków. Panel nie zmienia
położenia nagłówka ani kafelków. Po udanym zapisie pokazuje potwierdzenie
przez 2,5 s; błąd lub konflikt nie mogą wywołać potwierdzenia sukcesu.
Animacja postępu respektuje ograniczenie ruchu.

## Wyjaśnienie uprawnień — SCRUM-208

`PermissionButton` utrzymuje akcje dodawania i edycji kierowców oraz pojazdów
w kolejności klawiatury także dla konta tylko do odczytu. Próba otwiera natywny
dialog „Brak uprawnień” ze wspólnym `FeedbackMessage` i wskazaniem wymaganej
roli. Dialog jest w górnej warstwie przeglądarki, więc pozostaje czytelny
w kafelku i wewnątrz szczegółów. Zamknięcie przywraca fokus do akcji.
Wywołanie formularza i zapis nadal wymagają uprawnień do edycji.
Dialog jest portalem do `body`, ma własną pułapkę fokusu i zatrzymuje
zdarzenia klawiatury, cancel i close przed obsługą nadrzędnego profilu.

## Profil kierowcy — SCRUM-209

Profil jest centralnym natywnym dialogiem o szerokości do 960 px, z pełnym
tłem `--surface`, nagłówkiem ze zdjęciem i zakładkami „Dane kierowcy” oraz
„Pojazdy”. Zakładki obsługują strzałki, Home i End. Formularz, wybór auta
i zapis zdjęcia chronią trwającą operację przed zamknięciem lub zmianą zakładki.
„Przejdź do przypisania pojazdu” otwiera zakładkę i od razu wybór pojazdu
z fokusem w wyszukiwaniu. Aktualne pojazdy i historia mają jawne etykiety.

Telefon w formularzu jest wymagany. Osobne pole prefiksu domyślnie pokazuje
+48, a cyfry numeru są grupowane po trzy. Wklejenie pełnego numeru
międzynarodowego rozdziela prefiks i numer. Odczyt starych rekordów bez
telefonu pozostaje dostępny. Zdjęcie kierowcy jest wspólne dla floty,
a jego zapis jest niezależny od danych formularza i preferencji układu.

## Formularz i szczegóły pojazdu — SCRUM-210

Dodawanie pojazdu używa centralnego dialogu do 800 px, pełnej powierzchni
`--surface`, stałego nagłówka i stopki z zapisem oraz przewijanej treści.
Dane podstawowe mają dwie kolumny, a na telefonie jedną. Wymagane nazwa
i rejestracja są oznaczone tekstem. Opcjonalne terminy i przebieg, leasing
oraz parametry prawa jazdy są osobnymi rozwijanymi sekcjami. Błąd walidacji
otwiera odpowiednią sekcję i kieruje fokus do pola.

Szczegóły grupują dane w sekcje z parami etykieta–wartość. Kreska oznacza
brak danych i ma dostępny opis. Techniczne typy WEBFLEET mają polskie
etykiety, a niepoprawne nazwy zastępcze źródła nie są pokazywane jako nazwa
pojazdu. Prezentacja nie zmienia zapisanych wartości. Akcja edycji znajduje
się nad danymi. Siatka edycji ma najwyżej dwie kolumny.

Rejestr kart paliwowych na profilu compact utrzymuje wyszukiwanie i status
nad listą. Pozostałe filtry są w natywnym `details` z etykietą „Filtry dodatkowe”
i licznikiem aktywnych ustawień; zwinięcie nie resetuje filtrów. Panel używa
`--surface`, `--border` i `--radius-card`. Historia przypisań nie pokazuje
poprzedniej strony po nieudanym odczycie kolejnej.

## Zamykanie okien i przegląd pojazdu — SCRUM-222

Wspólny komponent `Dialog` używa natywnego okna modalnego. Nagłówek
z przyciskiem zamknięcia pozostaje widoczny podczas przewijania.
Kliknięcie lub stuknięcie rozpoczęte i zakończone na tle przechodzi
przez obsługę Escape, łącznie z blokadami zapisu i ochroną szkicu.
Przeciągnięcie z wnętrza okna i kliknięcie jego marginesu pozostawiają je otwarte.

Na karcie pojazdu przewija się treść aktywnej zakładki. W „Przeglądzie”
terminy badania i OC oraz liczby skanów są widoczne od razu. Każdy termin
rozwija osobną listę plików. Podsumowanie kosztów pozostaje widoczne przy
zwinięciu miesięcy. Każdy wpis serwisowy ma rozwijane szczegóły z dokumentami
i dostępnymi dla danej roli działaniami.
