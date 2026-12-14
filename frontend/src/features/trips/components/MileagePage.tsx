import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useState } from "react";
import { Route, Car, Gauge, FilePenLine, CircleHelp, ChevronRight, RefreshCw } from "lucide-react";
import { EmptyState } from "../../../shared/components/EmptyState";
import { api, ApiError } from "../../../shared/api/client";
import type { MileagePeriod } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { ListPagination } from "../../../shared/components/ListPagination";
import { useAuth } from "../../auth/AuthProvider";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { formatDistance, missingDetails, rowDay } from "../model/mileage-row";
import { initialPeriod, periodError } from "../model/mileage-period";
import { previousDay, warsawDay } from "../model/trip-day";
import { TripAnnotationEditor } from "./TripAnnotationEditor";
import { TripCoverageNote } from "./TripCoverageNote";
import { TripFileHistory } from "./TripFileHistory";
import { TripFileImport } from "./TripFileImport";
import { TripDictionaryPanel } from "./TripDictionaryPanel";
import type { TripDictionaryEntry } from "../model/dictionary";
import { LedgerView } from "./LedgerView";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

const kmFormat = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });
const kilometres = (value: number | null) => value === null ? "Brak danych" : `${kmFormat.format(value)} km`;
const tripTimeOfDay = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", hour: "2-digit", minute: "2-digit" });

/** Day of the trip start in Europe/Warsaw, weekday and a text weekend label (SCRUM-81). */
function TripRowDate({ start }: { start: string }) {
  const day = rowDay(start);
  return <span className="mileage-trip-date">
    <strong title={day?.weekdayName}>{day ? `${day.weekday} ${day.date.slice(0, 5)}` : "Brak daty"}</strong>
    <small>{tripTimeOfDay.format(new Date(start))}</small>
    {day?.weekend && <span className="mileage-weekend">Weekend</span>}
  </span>;
}

/** Purpose and named gaps; overlapping gaps are all listed, never an empty, unexplained row. */
function TripRowGaps({ purpose, driver }: { purpose: string | null; driver: string | null | undefined }) {
  const missing = missingDetails({ purpose, driver });
  const text = [purpose?.trim(), ...missing].filter(Boolean).join(" · ");
  return <small className={missing.length ? "mileage-missing" : ""}>{text}</small>;
}

type MileageMode = "period" | "month";

/** SCRUM-71: the period view (SCRUM-62) stays the default; the monthly log of all vehicles is a second mode. */
export function MileagePage() {
  const { user } = useAuth();
  const [mode, setMode] = useState<MileageMode>("period");
  const [purposes, setPurposes] = useState<TripDictionaryEntry[]>([]);
  // An unsaved draft of either view blocks switching: the other view would unmount it.
  const [viewDirty, setViewDirty] = useState(false);
  const canEdit = user?.role === "editor" || user?.role === "admin";
  const modes: [MileageMode, string][] = [["period", "Okres pojazdu"], ["month", "Miesiąc (wszystkie pojazdy)"]];
  return <div className="mileage-page">
    <div role="tablist" aria-label="Widok ewidencji" className="ledger-mode">
      {modes.map(([value, label]) => <button key={value} type="button" role="tab" aria-selected={mode === value}
        className={`button ${mode === value ? "button-primary" : "button-secondary"}`}
        disabled={viewDirty && mode !== value} onClick={() => setMode(value)}>{label}</button>)}
    </div>
    {viewDirty && <p className="mileage-help">Zapisz albo anuluj edycję wpisu przed zmianą widoku.</p>}
    {mode === "period" ? <PeriodView canEdit={canEdit} purposes={purposes} onDirty={setViewDirty} />
      : <LedgerView canEdit={canEdit} purposes={purposes} today={warsawDay()} onDirty={setViewDirty} />}
    <TripDictionaryPanel canEdit={canEdit} onPurposesChanged={setPurposes} />
  </div>;
}

function PeriodView({ canEdit, purposes, onDirty }: {
  canEdit: boolean; purposes: TripDictionaryEntry[]; onDirty: (value: boolean) => void;
}) {
  const [initial] = useState(() => initialPeriod());
  const { user } = useAuth();
  const [fileRevision, setFileRevision] = useState(0);
  // Recomputed on render: the page may stay open past Warsaw midnight.
  const today = warsawDay();
  const [from, setFrom] = useState(initial.from);
  const [through, setThrough] = useState(initial.through);
  const rangeError = periodError(from, through);
  const [vehicle, setVehicle] = useState<{ id: string; name: string } | null>(null);
  const vehicleId = vehicle?.id;
  const [data, setData] = useState<MileagePeriod | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [selected, setSelected] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  const [recheck, setRecheck] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // An invalid range or no vehicle means no active request: clear any pending status.
    if (!vehicleId || rangeError) {
      setLoading(false);
      return;
    }
    const request = new AbortController();
    const query = new URLSearchParams({
      vehicle_id: vehicleId, from_day: from, through, page: String(page), page_size: String(pageSize),
    });
    setLoading(true);
    setError("");
    api<MileagePeriod>(`/trips/mileage?${query}`, { signal: request.signal })
      .then(value => { if (!request.signal.aborted) setData(value); })
      .catch((failure: unknown) => {
        if (request.signal.aborted) return;
        setError(failure instanceof ApiError && failure.status === 422
          ? "Wybierz prawidłowy okres do 93 dni."
          : withErrorReference("Nie można pobrać ewidencji.", failure));
      })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [vehicleId, from, through, page, pageSize, recheck, rangeError]);

  const resetView = () => {
    setData(null);
    setError("");
    setSelected(null);
    setPage(1);
  };
  const edited = data?.items.find(trip => trip.id === selected);

  const unknown = data?.total === 0 && data.coverage?.state !== "complete";
  // Every report of the period is in and lists no trip: a real zero, not missing data.
  const knownKm = data?.total === 0 && !unknown ? 0 : data?.summary.known_km ?? null;
  const stats = data ? [
    { label: "Przejazdy w okresie", value: unknown ? "—" : data.total, hint: "Aktywne wpisy w wybranym zakresie", icon: Route },
    { label: "Suma znanych kilometrów", value: kilometres(knownKm), hint: "Znane dystanse, bez wycofanych wpisów", icon: Gauge },
    { label: "Brak celu", value: unknown ? "—" : data.summary.missing_purpose, hint: "Przejazdy do uzupełnienia", icon: FilePenLine },
    { label: "Brak dystansu", value: unknown ? "—" : data.summary.missing_distance, hint: "Braki w danych źródłowych", icon: CircleHelp },
  ] : [];

  return <>
    {canEdit && <TripFileImport key={user?.id} disabled={dirty} onImported={() => { setFileRevision(value => value + 1); setRecheck(value => value + 1); }} />}
    <TripFileHistory key={fileRevision} disabled={dirty} onSelect={value => {
      resetView(); setVehicle({ id: value.id, name: value.name });
      setFrom(value.from); setThrough(value.through);
    }} />
    <section className="widget mileage-filters" aria-label="Filtry ewidencji">
      <header className="mileage-section-heading">
        <div><h2><Route size={19} aria-hidden="true" /> Ewidencja pojazdu</h2>
          <p>Wybierz pojazd i okres, aby przejrzeć przejazdy i uzupełnić ich cele.</p></div>
        <span className="mileage-tag">Raport pomocniczy</span>
      </header>
      <div className="mileage-filter-row">
        <VehiclePicker selected={vehicle} disabled={dirty} compact
          onSelect={next => { resetView(); setVehicle(next); }} />
        <div className="mileage-dates">
          <div><span>Od dnia</span><DatePicker label="Od dnia" value={from} required maxDate={through} disabled={dirty}
            onChange={day => { if (day && day !== from) { resetView(); setFrom(day); } }} /></div>
          <div><span>Do dnia</span><DatePicker label="Do dnia" value={through} required minDate={from} maxDate={today}
            disabled={dirty} onChange={day => { if (day && day !== through) { resetView(); setThrough(day); } }} /></div>
          <button className="button button-secondary" type="button" disabled={dirty} onClick={() => {
            const yesterday = previousDay(today);
            if (from === yesterday && through === yesterday) return;
            resetView(); setFrom(yesterday); setThrough(yesterday);
          }}>Wczoraj</button>
        </div>
      </div>
      {dirty && <p className="mileage-help">Zapisz albo anuluj edycję przejazdu przed zmianą pojazdu lub okresu.</p>}
      {rangeError && <FeedbackMessage tone="error" className="form-error">{rangeError}</FeedbackMessage>}
    </section>

    {!vehicle && <section className="widget mileage-intro">
      <EmptyState icon={Car} title="Zacznij od wyboru pojazdu"
        description="Wybierz pojazd, aby obliczyć kilometry i sprawdzić wpisy." />
      <p>Przejazdy pozostają zapisane w historii. Tutaj uzupełniasz ich cel i opis.</p>
    </section>}
    {loading && !rangeError && <FeedbackMessage tone="info" className="workspace-message mileage-feedback">Pobieranie ewidencji…</FeedbackMessage>}
    {error && <FeedbackMessage tone="error" className="widget mileage-feedback"><p><ErrorText message={error} /></p>
      <button className="button button-secondary" type="button" onClick={() => setRecheck(value => value + 1)}>
        <RefreshCw size={15} aria-hidden="true" /> Ponów odczyt
      </button>
    </FeedbackMessage>}
    {data && <section aria-label="Podsumowanie ewidencji" className="mileage-results" aria-busy={loading}>
      <div className="widget mileage-section-heading mileage-selected-heading">
        <div><span className="eyebrow">WYBRANY POJAZD</span><h2>{vehicle?.name}</h2></div>
        <span className="mileage-tag">{canEdit ? "Cele i opisy do edycji" : "Tylko odczyt"}</span>
      </div>
      <dl className="mileage-stats">{stats.map(({ label, value, hint, icon: Icon }) => <div className="widget" key={label}>
        <dt><Icon size={17} aria-hidden="true" /><span>{label}<small>{hint}</small></span></dt><dd>{value}</dd>
      </div>)}</dl>
      <div className="mileage-coverage"><CircleHelp size={18} aria-hidden="true" /><div>
        <TripCoverageNote coverage={data.coverage} />
        <p>Okres do 93 dni. Przejazd jest liczony według dnia rozpoczęcia; braków źródła nie zastępujemy zerami.</p>
      </div></div>
      <div className={`mileage-content${edited ? " mileage-has-editor" : ""}`}>
        <section className="widget mileage-log" aria-label="Zapisane przejazdy">
          <header className="mileage-log-header"><div><h3>Przejazdy w okresie</h3>
            <p>{canEdit ? "Wybierz wpis, aby uzupełnić cel i opis." : "Wybierz wpis, aby zobaczyć cel i opis."}</p></div>
            {data.total > 0 && <span className="mileage-tag">{data.total} {({ one: "wpis", few: "wpisy", many: "wpisów", other: "wpisu" } as Record<string, string>)[new Intl.PluralRules("pl").select(data.total)]}</span>}
          </header>
          {!data.total && <EmptyState icon={Route}
            title={data.coverage?.state === "complete" ? "Brak przejazdów w tym okresie." : "Historia nie jest jeszcze kompletna"}
            description={data.coverage?.state === "complete" ? "Zmień okres lub wybierz inny pojazd." : "Brak przejazdów w dotychczas pobranych raportach. Część dni nie została jeszcze zsynchronizowana, więc wynik może być niepełny."} />}
          {data.items.length > 0 && <ul className="mileage-trip-list" aria-label="Przejazdy w ewidencji">
            {data.items.map(trip => <li key={trip.id}>
              <button className="mileage-trip-row" type="button" aria-pressed={selected === trip.id}
                disabled={dirty && selected !== trip.id} onClick={() => setSelected(trip.id)}>
                <TripRowDate start={trip.start_at} />
                <span className="mileage-trip-route"><strong>{trip.start_address || "Brak miejsca rozpoczęcia"}</strong>
                  <span>→ {trip.end_address || "Brak miejsca zakończenia"}</span>
                  <TripRowGaps purpose={trip.annotation.purpose} driver={trip.annotation.driver?.display_name ?? trip.driver_id} /></span>
                <strong className={`mileage-trip-distance${trip.distance_km === null ? " mileage-missing" : ""}`}>{formatDistance(trip.distance_km)}</strong>
                <ChevronRight size={17} aria-hidden="true" />
              </button>
            </li>)}
          </ul>}
          {data.total > 0 && <ListPagination page={page} pageSize={pageSize} total={data.total}
            loading={loading || dirty} label="Przejazdy w ewidencji"
            onPage={next => { setData(null); setSelected(null); setPage(next); }}
            onPageSize={size => { resetView(); setPageSize(size); }} />}
        </section>
        {edited && <aside className="widget mileage-editor"><TripAnnotationEditor key={edited.id} trip={edited}
          canEdit={canEdit} purposes={purposes} onDirty={setDirty} onSaved={() => setRecheck(value => value + 1)} /></aside>}
      </div>
    </section>}
  </>;
}
