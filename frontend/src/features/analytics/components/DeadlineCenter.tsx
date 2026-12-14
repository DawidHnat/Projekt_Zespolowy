import { useEffect, useId, useState } from "react";
import { CalendarClock, RefreshCw, SlidersHorizontal } from "lucide-react";
import type { DeadlineCase } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { ListPagination } from "../../../shared/components/ListPagination";
import { WidgetFrame } from "../../../shared/components/WidgetFrame";
import { useAuth } from "../../auth/AuthProvider";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { useFleet } from "../../fleet/model/FleetProvider";
import {
  KIND_LABELS, STATE_LABELS, TILES, TILE_LABELS, URGENCY_LABELS,
  displayDay, dueText, resolutionText, ringGradient, ringSegments,
  type DeadlineState, type DeadlineTile, type RingMode,
} from "../model/deadlines";
import { DEFAULT_FILTERS, useAlertPreferences, useDeadlines, type DeadlineFilters } from "../model/useDeadlines";

type Pending = { id: string; action: "done" | "closed" | "date" } | null;

/** SCRUM-69: one shared queue of inspection and OC deadlines from the vehicle card. */
export function DeadlineCenter() {
  const id = useId();
  const { user } = useAuth();
  const canEdit = user?.role === "admin" || user?.role === "editor";
  const fleet = useFleet();
  const [filters, setFilters] = useState<DeadlineFilters>(DEFAULT_FILTERS);
  const [vehicle, setVehicle] = useState<{ id: string; name: string } | null>(null);
  const [pending, setPending] = useState<Pending>(null);
  const [reason, setReason] = useState("");
  const [newDate, setNewDate] = useState("");
  const deadlines = useDeadlines(filters);
  const prefs = useAlertPreferences();
  const data = deadlines.data;
  const set = (patch: Partial<DeadlineFilters>) => setFilters(current => ({ ...current, page: 1, ...patch }));
  // Closing the last case of a later page must not leave an empty page behind.
  const emptyPage = !!data && data.items.length === 0 && filters.page > 1;
  useEffect(() => { if (emptyPage) setFilters(current => ({ ...current, page: 1 })); }, [emptyPage]);
  const visibleTiles = TILES.filter(tile => !prefs.value.hiddenTiles.includes(tile));

  const startPending = (item: DeadlineCase, action: "done" | "closed" | "date") => {
    setPending({ id: item.id, action });
    setReason("");
    setNewDate(item.current_due_on ?? item.due_on);
  };
  const submitPending = async (item: DeadlineCase) => {
    if (!pending) return;
    const ok = pending.action === "date"
      ? await deadlines.changeDate(item, newDate)
      : await deadlines.changeState(item, pending.action, reason.trim());
    if (ok) setPending(null);
  };

  const tileValue = (tile: DeadlineTile) => {
    if (!data) return "—";
    if (tile === "most_urgent") {
      const top = data.summary.most_urgent;
      return top ? `${top.vehicle.name} · ${dueText(top.days_left)}` : "Brak";
    }
    return String(data.summary[tile]);
  };

  return <WidgetFrame title="Terminy OC i badań technicznych" icon={CalendarClock} className="deadline-center">
    <p className="alert-note">
      Wspólna kolejka zespołu. Pilne: badanie do {data?.thresholds.inspection_urgent_days ?? 7} dni,
      OC do {data?.thresholds.insurance_urgent_days ?? 14} dni; ostrzeżenie od {data?.thresholds.soon_days ?? 30} dni
      przed terminem. Odczyt zapisuje się tylko dla Ciebie i nie rozwiązuje sprawy.
      Kafelki liczą otwarte alerty w wybranych filtrach (pojazd, typ, pilność, odczyt), na wszystkich stronach.
    </p>

    <div className="deadline-overview">
      <dl className="deadline-tiles" aria-label="Podsumowanie alertów terminów">
        {visibleTiles.map(tile => <div key={tile} className={`deadline-tile deadline-tile-${tile}`}>
          <dt>{TILE_LABELS[tile]}</dt><dd>{tileValue(tile)}</dd>
        </div>)}
      </dl>
      {data && <figure className="deadline-ring">
        <div className="deadline-ring-chart" style={{ background: ringGradient(ringSegments(data.summary, prefs.value.ring)) }}
          role="img" aria-label={`Podział otwartych alertów według: ${prefs.value.ring === "kind" ? "typu" : "pilności"}`}>
          <span>{data.summary.open}</span>
        </div>
        <figcaption>
          <div role="radiogroup" aria-label="Podział pierścienia" className="deadline-ring-mode">
            {(["urgency", "kind"] as RingMode[]).map(mode => <label key={mode}>
              <input type="radio" name={`${id}-ring`} checked={prefs.value.ring === mode}
                disabled={!prefs.ready || prefs.saving}
                onChange={() => void prefs.save({ ...prefs.value, ring: mode })} />
              {mode === "urgency" ? "Pilność" : "Typ"}
            </label>)}
          </div>
          <ul aria-label="Legenda pierścienia">
            {ringSegments(data.summary, prefs.value.ring).map(part => <li key={part.key}>
              <span className={`deadline-dot deadline-ring-${part.tone}`} aria-hidden="true" />{part.label}: {part.count}
            </li>)}
          </ul>
        </figcaption>
      </figure>}
    </div>

    <details className="deadline-customize">
      <summary><SlidersHorizontal size={15} aria-hidden="true" /> Dostosuj kafelki</summary>
      <fieldset>
        <legend>Widoczne kafelki (zapisywane na Twoim koncie)</legend>
        {TILES.map(tile => <label key={tile}>
          <input type="checkbox" checked={!prefs.value.hiddenTiles.includes(tile)} disabled={!prefs.ready || prefs.saving}
            onChange={event => void prefs.save({
              ...prefs.value,
              hiddenTiles: event.target.checked
                ? prefs.value.hiddenTiles.filter(item => item !== tile)
                : [...prefs.value.hiddenTiles, tile],
            })} />
          {TILE_LABELS[tile]}
        </label>)}
      </fieldset>
      {prefs.error && <FeedbackMessage tone="error"><ErrorText message={prefs.error} /></FeedbackMessage>}
    </details>

    {data && (data.missing_dates.inspection > 0 || data.missing_dates.insurance > 0) &&
      <FeedbackMessage tone="warning" announce={false}>
        Bez terminu badania: {data.missing_dates.inspection} poj., bez terminu OC: {data.missing_dates.insurance} poj.
        Brak daty to brak danych, nie ważny dokument — uzupełnij go w kartotece pojazdu.
      </FeedbackMessage>}

    <div className="deadline-filters">
      <label>Szukaj<input type="search" aria-label="Szukaj alertu terminu" value={filters.q}
        placeholder="Nazwa lub rejestracja" onChange={event => set({ q: event.target.value })} /></label>
      <label>Stan<select aria-label="Stan alertu terminu" value={filters.state}
        onChange={event => set({ state: event.target.value as DeadlineFilters["state"] })}>
        <option value="active">Otwarte (aktywne i do zrobienia)</option>
        <option value="open">Aktywne</option><option value="todo">Do zrobienia</option>
        <option value="done">Wykonane</option><option value="closed">Zamknięte</option><option value="all">Wszystkie</option>
      </select></label>
      <label>Typ<select aria-label="Typ terminu" value={filters.kind}
        onChange={event => set({ kind: event.target.value as DeadlineFilters["kind"] })}>
        <option value="">Wszystkie typy</option><option value="inspection">Badanie techniczne</option><option value="insurance">Polisa OC</option>
      </select></label>
      <label>Pilność<select aria-label="Pilność terminu" value={filters.urgency}
        onChange={event => set({ urgency: event.target.value as DeadlineFilters["urgency"] })}>
        <option value="">Każda pilność</option><option value="overdue">Po terminie</option><option value="today">Dzisiaj</option>
        <option value="urgent">Pilne</option><option value="soon">Wkrótce</option>
      </select></label>
      <label>Sortowanie<select aria-label="Sortowanie alertów terminów" value={filters.sort}
        onChange={event => set({ sort: event.target.value as DeadlineFilters["sort"] })}>
        <option value="due_asc">Najbliższy termin</option><option value="due_desc">Najdalszy termin</option><option value="vehicle">Pojazd A–Z</option>
      </select></label>
      <div className="deadline-vehicle-filter">
        <VehiclePicker compact legend="Pojazd alertu" selected={vehicle} disabled={false}
          onSelect={choice => { setVehicle(choice); set({ vehicleId: choice.id }); }} />
        {vehicle && <button type="button" className="button button-secondary"
          onClick={() => { setVehicle(null); set({ vehicleId: "" }); }}>Wszystkie pojazdy</button>}
      </div>
      <button type="button" className="button button-secondary" disabled={deadlines.loading} onClick={deadlines.refresh}>
        <RefreshCw size={15} aria-hidden="true" />Odśwież
      </button>
    </div>

    {deadlines.notice && <FeedbackMessage tone={deadlines.notice.tone}>
      {deadlines.notice.tone === "error" ? <ErrorText message={deadlines.notice.text} /> : deadlines.notice.text}
    </FeedbackMessage>}
    {deadlines.error && <div role="alert" className="workspace-message">
      <p><ErrorText message={deadlines.error} /></p>
      <button type="button" className="button button-secondary" onClick={deadlines.refresh}>Ponów odczyt terminów</button>
    </div>}
    {!data && !deadlines.error && <FeedbackMessage tone="info">Pobieranie alertów terminów…</FeedbackMessage>}

    {data && (data.items.length === 0
      ? <EmptyState icon={CalendarClock} title="Brak alertów terminów w tym widoku"
          description="Zmień filtry. Alert pojawia się 30 dni przed terminem badania lub OC zapisanym w kartotece pojazdu." />
      : <ul className="deadline-list" aria-label="Alerty terminów">
        {data.items.map(item => {
          const busy = deadlines.busy.endsWith(item.id);
          const open = pending?.id === item.id;
          return <li key={item.id} className={`deadline-item deadline-${item.urgency}${item.read_at ? "" : " deadline-unread"}`}>
            <div className="deadline-main">
              <strong>{item.vehicle.name}{item.vehicle.license_plate ? ` · ${item.vehicle.license_plate}` : ""}</strong>
              <span>{KIND_LABELS[item.kind]} · {displayDay(item.due_on)} · {dueText(item.days_left)}</span>
              <span className="deadline-badges">
                <span className={`deadline-badge deadline-badge-${item.urgency}`}>{URGENCY_LABELS[item.urgency]}</span>
                <span className="deadline-badge">{STATE_LABELS[item.state]}</span>
                {!item.read_at && <span className="deadline-badge">Nieprzeczytany</span>}
                {item.vehicle.archived && <span className="deadline-badge">Pojazd w archiwum</span>}
              </span>
              {resolutionText(item) && <small>{resolutionText(item)}</small>}
              {item.updated_by && <small>Ostatnia zmiana: {item.updated_by}</small>}
            </div>
            <div className="deadline-actions" role="group" aria-label={`Akcje: ${item.vehicle.name}, ${KIND_LABELS[item.kind]}`}>
              <button type="button" className="button button-secondary" onClick={() => fleet.inspect(item.vehicle.id, "service")}>
                Otwórz pojazd
              </button>
              <button type="button" className="button button-secondary" disabled={busy} onClick={() => void deadlines.toggleRead(item)}>
                {item.read_at ? "Oznacz jako nieprzeczytany" : "Oznacz jako przeczytany"}
              </button>
              {canEdit && (item.state === "open" || item.state === "todo") && <>
                {!item.vehicle.archived && <button type="button" className="button button-secondary" disabled={busy}
                  onClick={() => startPending(item, "date")}>Zmień termin</button>}
                <button type="button" className="button button-secondary" disabled={busy}
                  onClick={() => void deadlines.changeState(item, item.state === "open" ? "todo" : "open")}>
                  {item.state === "open" ? "Do zrobienia" : "Przywróć do aktywnych"}
                </button>
                <button type="button" className="button button-secondary" disabled={busy}
                  onClick={() => startPending(item, "done")}>Wykonane…</button>
                <button type="button" className="button button-secondary" disabled={busy}
                  onClick={() => startPending(item, "closed")}>Zamknij…</button>
              </>}
              {canEdit && (item.state === "done" || item.state === "closed") && item.resolution !== "date_changed" &&
                <button type="button" className="button button-secondary" disabled={busy}
                  onClick={() => void deadlines.changeState(item, "open" as DeadlineState)}>Przywróć</button>}
            </div>
            {open && pending && <form className="deadline-pending" aria-label={pending.action === "date" ? "Nowy termin" : "Powód"}
              onSubmit={event => { event.preventDefault(); void submitPending(item); }}>
              {pending.action === "date"
                ? <DatePicker label={item.kind === "inspection" ? "Następne badanie techniczne" : "OC ważne do"}
                    value={newDate} onChange={setNewDate} required />
                : <label>{pending.action === "done" ? "Powód obsłużenia bez zmiany terminu" : "Powód zamknięcia"}
                    <textarea required maxLength={500} rows={2} value={reason} onChange={event => setReason(event.target.value)} />
                  </label>}
              {pending.action === "done" && <small>Odhaczenie nie potwierdza ważności dokumentu. Informacja o terminie zostanie zachowana.</small>}
              <div className="deadline-pending-actions">
                <button type="submit" className="button button-primary"
                  disabled={busy || (pending.action === "date" ? !newDate : !reason.trim())}>
                  {pending.action === "date" ? "Zapisz termin" : pending.action === "done" ? "Oznacz jako wykonany" : "Zamknij alert"}
                </button>
                <button type="button" className="button button-secondary" onClick={() => setPending(null)}>Anuluj</button>
              </div>
            </form>}
          </li>;
        })}
      </ul>)}
    {data && data.total > 0 && <ListPagination label="Alerty terminów" page={filters.page} pageSize={filters.pageSize}
      total={data.total} loading={deadlines.loading}
      onPage={page => setFilters(current => ({ ...current, page }))}
      onPageSize={size => setFilters(current => ({ ...current, pageSize: size, page: 1 }))} />}
  </WidgetFrame>;
}
