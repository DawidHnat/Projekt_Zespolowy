// SCRUM-71: monthly mileage log of all vehicles, with manual entries, corrections and exclusions.
import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Ban, Car, CircleHelp, ExternalLink, FilePenLine, Gauge, GripVertical, MapPinned, Plus, RefreshCw, Route, Undo2, UserX } from "lucide-react";
import { api, ApiError } from "../../../shared/api/client";
import type { Ledger, LedgerEntry, LedgerOrder } from "../../../shared/api/generated/contracts";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { ListPagination } from "../../../shared/components/ListPagination";
import { withErrorReference } from "../../../shared/api/error-reference";
import { VehiclePhoto } from "../../fleet/components/VehiclePhoto";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { useFleet } from "../../fleet/model/FleetProvider";
import { useVehiclePreferences } from "../../fleet/model/VehiclePreferences";
import type { TripDictionaryEntry } from "../model/dictionary";
import {
  MISSING_LABELS, MONTH_NAMES, SORT_LABELS, currentMonth, directionsUrl, ledgerErrorMessage, monthValue, yearOptions,
  type LedgerSort,
  dropPlace, orderErrorMessage, reorderState,
} from "../model/ledger";
import { formatDistance, rowDay } from "../model/mileage-row";
import { LedgerEntryEditor } from "./LedgerEntryEditor";

const kmFormat = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });
const clock = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", hour: "2-digit", minute: "2-digit" });

function ExcludeForm({ entry, onDone, onCancel }: { entry: LedgerEntry; onDone: (entry: LedgerEntry) => void; onCancel: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return <form className="ledger-exclude" aria-label="Wyłączenie wpisu" onSubmit={async event => {
    event.preventDefault();
    if (!reason.trim()) { setError(ledgerErrorMessage("REASON_REQUIRED", "")); return; }
    setBusy(true); setError("");
    try {
      onDone(await api<LedgerEntry>(`/trips/${encodeURIComponent(entry.id)}/exclude`, {
        method: "POST", body: JSON.stringify({ version: entry.version, reason: reason.trim() }),
      }));
    } catch (err) {
      setError(err instanceof ApiError ? ledgerErrorMessage(err.code, withErrorReference("Nie można wyłączyć wpisu.", err))
        : withErrorReference("Nie można wyłączyć wpisu.", err));
    } finally { setBusy(false); }
  }}>
    <label>Powód wyłączenia <input maxLength={500} value={reason} autoFocus disabled={busy}
      onChange={e => setReason(e.target.value)} placeholder="np. przejazd prywatny" /></label>
    <small>Wpis zostaje w historii i audycie; nie liczy się do sum. Można go przywrócić.</small>
    {error && <FeedbackMessage tone="error" className="form-error"><ErrorText message={error} /></FeedbackMessage>}
    <div className="trip-annotation-actions">
      <button className="button button-primary" disabled={busy}>Wyłącz z ewidencji</button>
      <button className="button button-secondary" type="button" disabled={busy} onClick={onCancel}>Anuluj</button>
    </div>
  </form>;
}

export function LedgerView({ canEdit, purposes, today, onDirty }: {
  canEdit: boolean; purposes: TripDictionaryEntry[]; today: string; onDirty: (value: boolean) => void;
}) {
  const fleet = useFleet();
  const { photos } = useVehiclePreferences();
  const [month, setMonth] = useState(() => currentMonth());
  const [vehicle, setVehicle] = useState<{ id: string; name: string } | null>(null);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<LedgerSort>("order");
  const [excluded, setExcluded] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  // The result is tied to its query: another month/filter never shows these rows.
  const [result, setResult] = useState<{ key: string; data: Ledger } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [recheck, setRecheck] = useState(0);
  // "new" opens the manual entry form; an id opens that entry.
  const [editing, setEditing] = useState<string | null>(null);
  // The edited entry is kept apart from the list: a refresh that no longer lists it
  // (moved to another month or vehicle by someone else) must not unmount the draft.
  const [editedEntry, setEditedEntry] = useState<LedgerEntry | null>(null);
  const [excluding, setExcluding] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  const [notice, setNotice] = useState("");
  // SCRUM-72: one move at a time; the next one needs the version of the refreshed list.
  const [moving, setMoving] = useState<string | null>(null);
  const [orderError, setOrderError] = useState("");
  const [dragged, setDragged] = useState<string | null>(null);
  const [drop, setDrop] = useState<{ id: string; place: "before" | "after" } | null>(null);
  const [year, monthNumber] = month.split("-").map(Number);
  const currentYear = Number(today.slice(0, 4));

  useEffect(() => {
    // An open editor cancels a pending search: the query must not change under a draft.
    // The typed text is applied after the editor closes.
    const next = query.trim();
    if (editing || next === search) return;
    const timer = window.setTimeout(() => { setSearch(next); setPage(1); }, 300);
    return () => window.clearTimeout(timer);
  }, [query, search, editing]);

  const params = new URLSearchParams({ month, sort, page: String(page), page_size: String(pageSize) });
  if (vehicle) params.set("vehicle_id", vehicle.id);
  if (search) params.set("q", search);
  if (excluded) params.set("excluded", "true");
  const key = params.toString();
  const data = result?.key === key ? result.data : null;

  useEffect(() => {
    const request = new AbortController();
    setLoading(true); setError("");
    api<Ledger>(`/trips/ledger?${key}`, { signal: request.signal })
      .then(value => { if (!request.signal.aborted) setResult({ key, data: value }); })
      .catch((failure: unknown) => {
        if (!request.signal.aborted) setError(withErrorReference("Nie można pobrać ewidencji miesiąca.", failure));
      })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [key, recheck]);

  const reset = (apply: () => void) => {
    setEditing(null); setExcluding(null); setNotice(""); setOrderError(""); setPage(1); apply();
  };
  const refresh = () => setRecheck(value => value + 1);
  const restore = async (entry: LedgerEntry) => {
    setNotice("");
    try {
      await api<LedgerEntry>(`/trips/${encodeURIComponent(entry.id)}/restore`, {
        method: "POST", body: JSON.stringify({ version: entry.version }),
      });
      setNotice("Wpis przywrócono do ewidencji."); refresh();
    } catch (err) {
      setError(err instanceof ApiError ? ledgerErrorMessage(err.code, withErrorReference("Nie można przywrócić wpisu.", err))
        : withErrorReference("Nie można przywrócić wpisu.", err));
    }
  };
  const edited = editing && editing !== "new" ? editedEntry : null;
  const reorder = reorderState({ canEdit, vehicle: !!vehicle, sort, excludedView: excluded });
  const canMove = reorder.enabled && !!data?.order && !moving && !loading && !dirty;
  const move = async (entry: LedgerEntry, change: { step: -1 | 1 } | { target_id: string; place: "before" | "after" }) => {
    if (!data?.order || moving) return;
    setMoving(entry.id); setNotice(""); setOrderError("");
    try {
      await api<LedgerOrder>("/trips/ledger/order", {
        method: "POST",
        body: JSON.stringify({ vehicle_id: data.order.vehicle_id, month, version: data.order.version, trip_id: entry.id, ...change }),
      });
      setNotice("Zmieniono kolejność tras.");
    } catch (err) {
      setOrderError(err instanceof ApiError ? orderErrorMessage(err.code, withErrorReference("Nie można zmienić kolejności.", err))
        : withErrorReference("Nie można zmienić kolejności.", err));
    } finally {
      setMoving(null); setDragged(null); setDrop(null); refresh();
    }
  };
  const summary = data?.summary;
  const stats = summary ? [
    { label: "Trasy", value: summary.trips, hint: `W miesiącu, bez wyłączonych (${summary.excluded})`, icon: Route },
    { label: "Suma kompletnych km", value: `${kmFormat.format(summary.complete_km)} km`, hint: "Tylko wpisy z celem, kierowcą i długością", icon: Gauge },
    { label: "Brak kierowcy", value: summary.missing_driver, hint: "Wpisy do uzupełnienia", icon: UserX },
    { label: "Brak celu", value: summary.missing_purpose, hint: `Braki długości: ${summary.missing_distance}`, icon: FilePenLine },
  ] : [];
  const firstDay = `${month}-01`;
  const newDay = month === today.slice(0, 7) ? today : firstDay;

  return <div className="ledger-view">
    <section className="widget mileage-filters" aria-label="Filtry ewidencji miesiąca">
      <header className="mileage-section-heading">
        <div><h2><Route size={19} aria-hidden="true" /> Ewidencja miesiąca</h2>
          <p>Wszystkie pojazdy w miesiącu. Dopisz przejazd ręcznie, skoryguj wpis WEBFLEET albo wyłącz go z powodem.</p></div>
        {canEdit && <button className="button button-primary" type="button" disabled={dirty}
          onClick={() => { setExcluding(null); setNotice(""); setEditing("new"); }}>
          <Plus size={15} aria-hidden="true" /> Dodaj ręczny wpis</button>}
      </header>
      <div className="ledger-filter-grid">
        <label>Miesiąc <select value={monthNumber} disabled={dirty}
          onChange={e => reset(() => setMonth(monthValue(year, Number(e.target.value))))}>
          {MONTH_NAMES.map((name, index) => <option key={name} value={index + 1}
            disabled={monthValue(year, index + 1) > today.slice(0, 7)}>{name}</option>)}
        </select></label>
        <label>Rok <select value={year} disabled={dirty} onChange={e => reset(() => {
          const next = monthValue(Number(e.target.value), monthNumber);
          setMonth(next > today.slice(0, 7) ? today.slice(0, 7) : next);
        })}>
          {yearOptions(currentYear).map(value => <option key={value} value={value}>{value}</option>)}
        </select></label>
        <label>Szukaj <input type="search" value={query} placeholder="Miejsce, cel, kierowca, pojazd" disabled={dirty}
          onChange={e => setQuery(e.target.value)} /></label>
        <label>Sortowanie <select value={sort} disabled={dirty} onChange={e => reset(() => setSort(e.target.value as LedgerSort))}>
          {(Object.keys(SORT_LABELS) as LedgerSort[]).map(key => <option key={key} value={key}>{SORT_LABELS[key]}</option>)}
        </select></label>
      </div>
      <div className="ledger-filter-row">
        <VehiclePicker selected={vehicle} compact disabled={dirty} legend="Pojazd (opcjonalnie)"
          onSelect={next => reset(() => setVehicle(next))} />
        {vehicle && <button className="button button-secondary" type="button" disabled={dirty}
          onClick={() => reset(() => setVehicle(null))}>Wszystkie pojazdy</button>}
        <label className="ledger-check"><input type="checkbox" checked={excluded} disabled={dirty}
          onChange={e => reset(() => setExcluded(e.target.checked))} /> Pokaż tylko wyłączone</label>
      </div>
      {dirty && <p className="mileage-help">Zapisz albo anuluj edycję wpisu przed zmianą filtrów.</p>}
    </section>

    {loading && <FeedbackMessage tone="info" className="workspace-message mileage-feedback">Pobieranie ewidencji…</FeedbackMessage>}
    {error && <FeedbackMessage tone="error" className="widget mileage-feedback"><p><ErrorText message={error} /></p>
      <button className="button button-secondary" type="button" onClick={refresh}><RefreshCw size={15} aria-hidden="true" /> Ponów odczyt</button>
    </FeedbackMessage>}
    {notice && <FeedbackMessage tone="success" className="workspace-message mileage-feedback">{notice}</FeedbackMessage>}

    {data && <section className="mileage-results" aria-label="Podsumowanie miesiąca" aria-busy={loading}>
      <dl className="mileage-stats">{stats.map(({ label, value, hint, icon: Icon }) => <div className="widget" key={label}>
        <dt><Icon size={17} aria-hidden="true" /><span>{label}<small>{hint}</small></span></dt><dd>{value}</dd>
      </div>)}</dl>
      <div className="mileage-coverage"><CircleHelp size={18} aria-hidden="true" /><div>
        <p>Przejazd należy do dnia rozpoczęcia w czasie polskim. Suma obejmuje tylko kompletne wpisy; braków nie zastępujemy zerami.</p>
        <p>Link „Wskazówki” prowadzi do Google Maps między zapisanymi miejscami — to nie jest rzeczywisty ślad przejazdu.</p>
      </div></div>
      <div className={`mileage-content${editing ? " mileage-has-editor" : ""}`}>
        <section className="widget mileage-log" aria-label="Wpisy miesiąca">
          <header className="mileage-log-header"><div>
            <h3>{excluded ? "Wyłączone wpisy" : "Wpisy w miesiącu"} · {MONTH_NAMES[monthNumber - 1]} {year}</h3>
            <p>{vehicle ? vehicle.name : "Wszystkie pojazdy"}</p>
            {reorder.hint && <p className="ledger-order-hint">{reorder.hint}</p>}</div>
            {data.total > 0 && <span className="mileage-tag">{data.total} poz.</span>}
          </header>
          {orderError && <FeedbackMessage tone="error" className="form-error ledger-order-error"><ErrorText message={orderError} /></FeedbackMessage>}
          {!data.total && <EmptyState icon={Route}
            title={excluded ? "Brak wyłączonych wpisów" : "Brak wpisów w tym miesiącu"}
            description={search ? "Zmień wyszukiwanie lub filtry." : "Przejazdy WEBFLEET pojawią się po synchronizacji. Możesz dodać ręczny wpis."} />}
          {data.items.length > 0 && <ul className="ledger-list" aria-label="Wpisy ewidencji miesiąca">
            {data.items.map(entry => {
              const day = rowDay(entry.day);
              const route = directionsUrl(entry.start_label, entry.end_label);
              const label = `${day?.date ?? entry.day}, ${entry.start_label || "brak miejsca"}`;
              const movable = reorder.enabled && !entry.excluded && !!entry.movable;
              // Directions follow the full order of the month (API), not the filtered page.
              const first = !entry.movable?.up;
              const last = !entry.movable?.down;
              const continuity = entry.continuity;
              const dropClass = drop?.id === entry.id ? ` is-drop-${drop.place}` : "";
              return <li key={entry.id}
                className={`ledger-row${editing === entry.id ? " is-selected" : ""}${dragged === entry.id ? " is-dragged" : ""}${dropClass}`}
                aria-label={`Wpis ${day?.date ?? entry.day}, ${entry.vehicle.name}`}
                draggable={movable && canMove}
                onDragStart={event => { event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setData("text/plain", entry.id); setDragged(entry.id); }}
                onDragEnd={() => { setDragged(null); setDrop(null); }}
                onDragOver={event => {
                  if (!dragged || dragged === entry.id || !movable) return;
                  event.preventDefault();
                  const box = event.currentTarget.getBoundingClientRect();
                  const place = dropPlace(event.clientY, box.top, box.height);
                  if (drop?.id !== entry.id || drop.place !== place) setDrop({ id: entry.id, place });
                }}
                onDrop={event => {
                  event.preventDefault();
                  const source = data.items.find(item => item.id === dragged);
                  if (source && drop?.id === entry.id) void move(source, { target_id: entry.id, place: drop.place });
                  else { setDragged(null); setDrop(null); }
                }}>
                {drop?.id === entry.id && <span className="ledger-drop-hint">
                  {drop.place === "before" ? "Wstaw przed" : "Wstaw po"}
                </span>}
                <span className="mileage-trip-date">
                  <strong title={day?.weekdayName}>{day ? `${day.weekday} ${day.date.slice(0, 5)}` : entry.day}</strong>
                  <small>{entry.start_time_known ? clock.format(new Date(entry.start_at)) : "brak godziny"}{entry.end_at ? `–${clock.format(new Date(entry.end_at))}` : ""}</small>
                  {day?.weekend && <span className="mileage-weekend">Weekend</span>}
                </span>
                <span className="ledger-vehicle"><VehiclePhoto src={photos[entry.vehicle.id]} name={entry.vehicle.name} />
                  <span><strong>{entry.vehicle.name}</strong><small>{entry.vehicle.license_plate ?? ""}</small></span></span>
                <span className="mileage-trip-route">
                  <strong>{entry.start_label || "Brak miejsca rozpoczęcia"}</strong>
                  <span>→ {entry.end_label || "Brak miejsca zakończenia"}</span>
                  <small>{[entry.purpose?.trim(), entry.driver?.display_name].filter(Boolean).join(" · ")}</small>
                  <span className="ledger-badges">
                    {editing === entry.id && <span className="ledger-badge is-editing">{canEdit && !entry.excluded ? "W edycji" : "Podgląd"}</span>}
                    {entry.origin === "manual" && <span className="ledger-badge">Ręczny</span>}
                    {entry.corrected && <span className="ledger-badge">Skorygowany</span>}
                    {entry.excluded && <span className="ledger-badge is-muted" title={entry.excluded.reason ?? ""}>Wyłączony{entry.excluded.reason ? `: ${entry.excluded.reason}` : ""}</span>}
                    {!entry.excluded && entry.missing.map(key => <span key={key} className="ledger-badge is-warning">{MISSING_LABELS[key]}</span>)}
                    {continuity?.state === "warning" && <span className="ledger-badge is-danger">Niespójność z poprzednią trasą</span>}
                    {continuity?.state === "unknown" && <span className="ledger-badge is-muted">Ciągłość do sprawdzenia</span>}
                  </span>
                  {continuity?.state === "warning" && <small className="ledger-continuity is-danger">{continuity.warnings.join(" ")}</small>}
                  {(continuity?.unknown.length ?? 0) > 0 && <small className="ledger-continuity">{continuity!.unknown.join(" ")}</small>}
                </span>
                <strong className={`mileage-trip-distance${entry.distance_km === null ? " mileage-missing" : ""}`}>{formatDistance(entry.distance_km)}</strong>
                <span className="ledger-actions">
                  {movable && <span className="ledger-move" role="group" aria-label={`Kolejność wpisu ${label}`}>
                    <GripVertical size={16} aria-hidden="true" className="ledger-grip" />
                    <button className="button button-secondary" type="button" disabled={!canMove || first}
                      aria-label={`Przenieś wyżej: ${label}`} onClick={() => void move(entry, { step: -1 })}>
                      <ArrowUp size={14} aria-hidden="true" /> Wyżej</button>
                    <button className="button button-secondary" type="button" disabled={!canMove || last}
                      aria-label={`Przenieś niżej: ${label}`} onClick={() => void move(entry, { step: 1 })}>
                      <ArrowDown size={14} aria-hidden="true" /> Niżej</button>
                  </span>}
                  <button className="button button-secondary" type="button" disabled={dirty}
                    onClick={() => { setExcluding(null); setNotice(""); setEditedEntry(entry); setEditing(entry.id); }}>
                    {canEdit && !entry.excluded ? "Edytuj" : "Szczegóły"}</button>
                  {canEdit && !entry.excluded && <button className="button button-secondary" type="button" disabled={dirty}
                    onClick={() => { setEditing(null); setNotice(""); setExcluding(entry.id); }}><Ban size={14} aria-hidden="true" /> Wyłącz</button>}
                  {canEdit && entry.excluded && <button className="button button-secondary" type="button" disabled={dirty}
                    onClick={() => void restore(entry)}><Undo2 size={14} aria-hidden="true" /> Przywróć</button>}
                  {route && <a className="button button-secondary" href={route} target="_blank" rel="noreferrer noopener"
                    title="Trasa Google Maps między miejscami, nie rzeczywisty ślad przejazdu">
                    <MapPinned size={14} aria-hidden="true" /> Wskazówki <ExternalLink size={12} aria-hidden="true" /></a>}
                  <button className="button button-secondary" type="button" onClick={() => fleet.inspect(entry.vehicle.id)}>
                    <Car size={14} aria-hidden="true" /> Karta pojazdu</button>
                </span>
                {excluding === entry.id && <ExcludeForm entry={entry} onCancel={() => setExcluding(null)}
                  onDone={() => { setExcluding(null); setNotice("Wpis wyłączono z ewidencji. Znajdziesz go w widoku wyłączonych."); refresh(); }} />}
              </li>;
            })}
          </ul>}
          {data.total > 0 && <ListPagination page={page} pageSize={pageSize} total={data.total}
            loading={loading || dirty} label="Wpisy ewidencji miesiąca"
            onPage={next => { setEditing(null); setPage(next); }}
            onPageSize={size => reset(() => setPageSize(size))} />}
        </section>
        {editing && (editing === "new" || edited) && <aside className="widget mileage-editor">
          <LedgerEntryEditor key={editing} entry={edited} day={newDay} today={today} canEdit={canEdit} purposes={purposes}
            onDirty={setDirty} onClose={() => setEditing(null)}
            onSaved={() => {
              if (editing === "new") { setEditing(null); setNotice("Dodano ręczny wpis do ewidencji."); }
              refresh();
            }} />
        </aside>}
      </div>
    </section>}
  </div>;
}
