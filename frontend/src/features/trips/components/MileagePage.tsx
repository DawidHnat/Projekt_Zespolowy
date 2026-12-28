import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useRef, useState } from "react";
import { Route, Car, CalendarDays, Gauge, FilePenLine, CircleHelp, CircleCheck, Pencil, RefreshCw } from "lucide-react";
import { EmptyState } from "../../../shared/components/EmptyState";
import { api, ApiError } from "../../../shared/api/client";
import type { Annotation, MileagePeriod, Trip } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { ListPagination } from "../../../shared/components/ListPagination";
import { useAuth } from "../../auth/AuthProvider";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { formatDistance, rowDay } from "../model/mileage-row";
import { initialPeriod, periodError } from "../model/mileage-period";
import { previousDay, warsawDay } from "../model/trip-day";
import { TripAnnotationEditor, type AnnotationField } from "./TripAnnotationEditor";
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

const fields = [
  ["purpose", "Cel przejazdu", "Brak celu"],
  ["description", "Opis", "Dodaj opis"],
  ["driver", "Kierowca", "Brak kierowcy"],
] as const;

function TripCells({ trip, canEdit, disabled, onEdit }: {
  trip: Trip; canEdit: boolean; disabled: boolean; onEdit: (field: AnnotationField) => void;
}) {
  const { purpose, description, driver, driver_id } = trip.annotation;
  const values = {
    purpose, description,
    driver: driver?.display_name || (driver_id || trip.driver_id ? "Przypisany kierowca" : null),
  };
  return <div className="mileage-cells">
    {fields.map(([field, label, empty]) => {
      const value = values[field]?.trim();
      const content = <>
        <span className="mileage-cell-label">{label}</span>
        <span className="mileage-cell-value">{value || (!canEdit && field === "description" ? "Brak opisu" : empty)}</span>
      </>;
      return canEdit
        ? <button key={field} type="button" className="mileage-cell" data-empty={!value}
            disabled={disabled} onClick={() => onEdit(field)}>
            <span className="sr-only">Edytuj: </span>{content}<Pencil size={14} aria-hidden="true" />
          </button>
        : <div key={field} className="mileage-cell" data-empty={!value}>{content}</div>;
    })}
  </div>;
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
        className="button segment"
        disabled={viewDirty && mode !== value} onClick={() => setMode(value)}>
        {value === "period" ? <Car size={16} aria-hidden="true" /> : <CalendarDays size={16} aria-hidden="true" />}
        {label}
      </button>)}
    </div>
    {viewDirty && mode === "month" && <p className="mileage-help">Zapisz albo anuluj edycję wpisu przed zmianą widoku.</p>}
    {mode === "period" ? <PeriodView canEdit={canEdit} purposes={purposes} dirty={viewDirty} onDirty={setViewDirty} />
      : <LedgerView canEdit={canEdit} purposes={purposes} today={warsawDay()} onDirty={setViewDirty} />}
    <TripDictionaryPanel canEdit={canEdit} onPurposesChanged={setPurposes} />
  </div>;
}

function PeriodView({ canEdit, purposes, dirty, onDirty }: {
  canEdit: boolean; dirty: boolean; purposes: TripDictionaryEntry[]; onDirty: (value: boolean) => void;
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
  const [selected, setSelected] = useState<{ id: string; field: AnnotationField } | null>(null);
  const [savedId, setSavedId] = useState<string | null>(null);
  const activeRoute = useRef<HTMLButtonElement>(null);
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
    setSavedId(null);
    setPage(1);
  };
  const closeEditor = (refresh = false) => {
    activeRoute.current?.focus({ preventScroll: true });
    onDirty(false);
    setSelected(null);
    if (refresh) setRecheck(value => value + 1);
  };
  const saveRow = (trip: Trip, annotation: Annotation) => {
    // Only the missing purpose count can change when editing an annotation.
    setData(current => current && ({
      ...current,
      items: current.items.map(item => item.id === trip.id ? { ...item, annotation } : item),
      summary: {
        ...current.summary,
        missing_purpose: current.summary.missing_purpose
          + Number(!annotation.purpose?.trim()) - Number(!trip.annotation.purpose?.trim()),
      },
    }));
    setSavedId(trip.id);
    closeEditor();
  };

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
    <section className="widget mileage-filters" aria-label="Filtry ewidencji">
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
      {rangeError && <FeedbackMessage tone="error" className="form-error">{rangeError}</FeedbackMessage>}
    </section>

    {canEdit && <TripFileImport key={user?.id} disabled={dirty} onImported={() => { setFileRevision(value => value + 1); setRecheck(value => value + 1); }} />}
    <TripFileHistory key={fileRevision} disabled={dirty} onSelect={value => {
      resetView(); setVehicle({ id: value.id, name: value.name });
      setFrom(value.from); setThrough(value.through);
    }} />
    {!vehicle && <section className="widget mileage-intro">
      <EmptyState icon={Car} title="Zacznij od wyboru pojazdu"
        description="Wybierz pojazd, aby obliczyć kilometry i sprawdzić wpisy." />
    </section>}
    {loading && !rangeError && <FeedbackMessage tone="info" className="workspace-message mileage-feedback">Pobieranie ewidencji…</FeedbackMessage>}
    {error && <FeedbackMessage tone="error" className="widget mileage-feedback"><p><ErrorText message={error} /></p>
      <button className="button button-secondary" type="button" onClick={() => setRecheck(value => value + 1)}>
        <RefreshCw size={15} aria-hidden="true" /> Ponów odczyt
      </button>
    </FeedbackMessage>}
    {data && <section aria-label="Podsumowanie ewidencji" className="mileage-results" aria-busy={loading}>
      <div className="widget mileage-selected-heading">
        <header className="mileage-section-heading">
          <h2>{vehicle?.name}</h2>
          <span className="mileage-tag">{canEdit ? "Edycja w wierszu" : "Tylko odczyt"}</span>
        </header>
        <dl className="mileage-stats">{stats.map(({ label, value, hint, icon: Icon }) => <div key={label}>
          <dt title={hint}><Icon size={16} aria-hidden="true" />{label}</dt><dd>{value}</dd>
        </div>)}</dl>
        <div className="mileage-coverage"><CircleHelp size={16} aria-hidden="true" />
          <TripCoverageNote coverage={data.coverage} />
        </div>
      </div>
      <section className="widget mileage-log mileage-period-log" aria-label="Zapisane przejazdy">
        <header className="mileage-log-header"><h3>Przejazdy w okresie</h3>
          {data.total > 0 && <span className="mileage-tag">{data.total} {({ one: "wpis", few: "wpisy", many: "wpisów", other: "wpisu" } as Record<string, string>)[new Intl.PluralRules("pl").select(data.total)]}</span>}
        </header>
        {!data.total && <EmptyState icon={Route}
          title={data.coverage?.state === "complete" ? "Brak przejazdów w tym okresie." : "Historia nie jest jeszcze kompletna"}
          description={data.coverage?.state === "complete" ? "Zmień okres lub wybierz inny pojazd." : "Brak przejazdów w dotychczas pobranych raportach. Część dni nie została jeszcze zsynchronizowana, więc wynik może być niepełny."} />}
        {data.items.length > 0 && <>
          <div className="mileage-columns" aria-hidden="true">
            <span>Data i czas</span><span>Trasa</span><span>Dystans</span>
            {fields.map(([field, label]) => <span key={field}>{label}</span>)}
          </div>
          <ul className="mileage-trip-list" aria-label="Przejazdy w ewidencji">
            {data.items.map(trip => {
              const editing = selected?.id === trip.id;
              const disabled = dirty || loading;
              const edit = (field: AnnotationField) => {
                setSavedId(null);
                setSelected({ id: trip.id, field });
              };
              const route = <>
                <TripRowDate start={trip.start_at} />
                <span className="mileage-trip-route">
                  <strong>{trip.start_address || "Brak miejsca rozpoczęcia"}</strong>
                  <span>→ {trip.end_address || "Brak miejsca zakończenia"}</span>
                </span>
                <strong className={`mileage-trip-distance${trip.distance_km === null ? " mileage-missing" : ""}`}>
                  {formatDistance(trip.distance_km)}
                </strong>
              </>;
              return <li key={trip.id} className="mileage-trip-row" data-editing={editing}>
                {canEdit ? <button type="button" className="mileage-context" ref={editing ? activeRoute : undefined}
                  aria-expanded={editing} disabled={disabled && !editing} aria-disabled={editing && dirty}
                  onClick={() => {
                    if (dirty) return;
                    if (editing) closeEditor();
                    else edit("purpose");
                  }}>
                  {route}
                </button> : <div className="mileage-context">{route}</div>}
                {editing && canEdit
                  ? <TripAnnotationEditor trip={trip} canEdit={canEdit} purposes={purposes}
                      inline={{ field: selected.field, onCancel: closeEditor }} onDirty={onDirty}
                      onSaved={annotation => saveRow(trip, annotation)} />
                  : <TripCells trip={trip} canEdit={canEdit} disabled={disabled} onEdit={edit} />}
                {!canEdit && trip.annotation.driver?.historical_warning &&
                  <small className="mileage-row-note">{trip.annotation.driver.historical_warning}</small>}
                {savedId === trip.id && <span className="mileage-saved" role="status">
                  <CircleCheck size={15} aria-hidden="true" /> Zapisano zmiany
                </span>}
              </li>;
            })}
          </ul>
        </>}
        {data.total > 0 && <ListPagination page={page} pageSize={pageSize} total={data.total}
          loading={loading || dirty} label="Przejazdy w ewidencji"
          onPage={next => { setData(null); setSelected(null); setSavedId(null); setPage(next); }}
          onPageSize={size => { resetView(); setPageSize(size); }} />}
      </section>
    </section>}
  </>;
}
