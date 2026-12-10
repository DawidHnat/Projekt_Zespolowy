// SCRUM-71: create a manual entry or edit an entry of the monthly log.
import { useEffect, useId, useState, type FormEvent } from "react";
import { api, ApiError } from "../../../shared/api/client";
import type { LedgerEntry } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { withErrorReference } from "../../../shared/api/error-reference";
import { DriverPicker } from "../../drivers/components/DriverPicker";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { filterActivePurposes, type TripDictionaryEntry } from "../model/dictionary";
import { draftError, draftFromEntry, emptyDraft, ledgerErrorMessage, parseDistance, type EntryDraft } from "../model/ledger";
import { formatDistance } from "../model/mileage-row";

function failure(error: unknown, fallback: string) {
  return error instanceof ApiError ? ledgerErrorMessage(error.code, withErrorReference(fallback, error)) : withErrorReference(fallback, error);
}

const same = (a: EntryDraft, b: EntryDraft) => JSON.stringify(a) === JSON.stringify(b);

export function LedgerEntryEditor({ entry, day, today, canEdit, purposes, onSaved, onClose, onDirty }: {
  /** Null creates a manual entry. */
  entry: LedgerEntry | null;
  /** Initial day of a new entry. */
  day: string;
  today: string;
  canEdit: boolean;
  purposes: TripDictionaryEntry[];
  onSaved: (entry: LedgerEntry) => void;
  onClose: () => void;
  onDirty: (value: boolean) => void;
}) {
  const id = useId();
  const [base, setBase] = useState(entry);
  const [initial, setInitial] = useState(() => (entry ? draftFromEntry(entry) : emptyDraft(day)));
  const [draft, setDraft] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [conflict, setConflict] = useState(false);
  const manual = !base || base.origin === "manual";
  const editable = canEdit && !base?.excluded;
  const dirty = !same(draft, initial);
  const set = (patch: Partial<EntryDraft>) => { setDraft(value => ({ ...value, ...patch })); setNotice(""); };
  useEffect(() => { onDirty(dirty || busy); return () => onDirty(false); }, [dirty, busy, onDirty]);
  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);

  const body = () => {
    const text = (value: string) => value.trim() || null;
    const changed = (key: keyof EntryDraft) => JSON.stringify(draft[key]) !== JSON.stringify(initial[key]);
    const payload: Record<string, unknown> = {};
    if (manual && (!base || changed("day"))) payload.day = draft.day;
    if (manual && (!base || changed("vehicle"))) payload.vehicle_id = draft.vehicle?.id;
    if (manual && (!base || changed("start_time"))) payload.start_time = text(draft.start_time);
    if (manual && (!base || changed("end_time"))) payload.end_time = text(draft.end_time);
    if (!base || changed("start_label")) payload.start_label = text(draft.start_label);
    if (!base || changed("end_label")) payload.end_label = text(draft.end_label);
    if (!base || changed("distance")) payload.distance_km = parseDistance(draft.distance);
    // An unchanged (possibly inactive) historical driver is not sent again.
    if (!base || changed("driver")) payload.driver_id = draft.driver?.id ?? null;
    if (!base || changed("purpose")) payload.purpose = text(draft.purpose);
    if (!base || changed("description")) payload.description = text(draft.description);
    if (base) payload.version = base.version;
    return payload;
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const problem = draftError(draft, manual);
    if (problem) { setError(problem); return; }
    if (busy || !editable || conflict || (base && !dirty)) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const saved = await api<LedgerEntry>(base ? `/trips/${encodeURIComponent(base.id)}/entry` : "/trips/manual", {
        method: base ? "PATCH" : "POST", body: JSON.stringify(body()),
      });
      const next = draftFromEntry(saved);
      setBase(saved); setInitial(next); setDraft(next);
      setNotice(base ? "Zmiany wpisu zostały zapisane." : "Dodano ręczny wpis do ewidencji.");
      onSaved(saved);
    } catch (err) {
      setError(failure(err, "Nie można zapisać wpisu."));
      if (err instanceof ApiError && err.code === "VERSION_CONFLICT") setConflict(true);
    } finally { setBusy(false); }
  };

  /** Reads the current version and keeps what the user typed in the fields. */
  const reload = async () => {
    if (!base) return;
    setBusy(true);
    try {
      // By id, independent of the list filters, page or a move to another month/vehicle.
      const current = await api<LedgerEntry>(`/trips/${encodeURIComponent(base.id)}/entry`);
      const next = draftFromEntry(current);
      // Fields the user changed stay; untouched fields take the current values, so a
      // save does not silently erase what someone else wrote.
      const merged = Object.fromEntries(Object.keys(next).map(key => {
        const name = key as keyof EntryDraft;
        return [name, JSON.stringify(draft[name]) === JSON.stringify(initial[name]) ? next[name] : draft[name]];
      })) as EntryDraft;
      setBase(current); setInitial(next); setDraft(merged); setConflict(false); setError("");
      setNotice("Wczytano bieżącą wersję. Twoje zmienione pola zostały w formularzu, pozostałe pokazują bieżące wartości — sprawdź i zapisz ponownie.");
      onSaved(current);
    } catch (err) { setError(failure(err, "Nie można wczytać bieżącej wersji.")); }
    finally { setBusy(false); }
  };

  const suggestions = editable ? filterActivePurposes(purposes, draft.purpose).slice(0, 8) : [];
  const source = base?.source;
  const title = !base ? "Nowy ręczny wpis" : manual ? "Ręczny wpis" : "Przejazd WEBFLEET";

  return <form className="trip-annotation-form ledger-editor" onSubmit={submit} aria-label={title} aria-busy={busy}>
    <h3>{title}</h3>
    {!canEdit && <p>Masz dostęp tylko do odczytu.</p>}
    {base?.excluded && <p className="mileage-missing">Wpis jest wyłączony z ewidencji{base.excluded.reason ? `: ${base.excluded.reason}` : ""}. Przywróć go, aby edytować.</p>}
    {base && !manual && <p className="mileage-help">Data, godziny i pojazd pochodzą z WEBFLEET. Miejsca i długość możesz skorygować — oryginał zostaje zachowany.</p>}

    {manual ? <>
      <div className="ledger-editor-row">
        <div><span id={`${id}-day`}>Data przejazdu</span>
          <DatePicker label="Data przejazdu" value={draft.day} required maxDate={today} disabled={!editable || busy}
            onChange={value => value && set({ day: value })} /></div>
        <label>Początek <input inputMode="numeric" placeholder="GG:MM" maxLength={5} value={draft.start_time}
          readOnly={!editable || busy} onChange={e => set({ start_time: e.target.value })} /></label>
        <label>Koniec <input inputMode="numeric" placeholder="GG:MM" maxLength={5} value={draft.end_time}
          readOnly={!editable || busy} onChange={e => set({ end_time: e.target.value })} /></label>
      </div>
      <VehiclePicker selected={draft.vehicle} compact disabled={!editable || busy} legend="Pojazd wpisu"
        onSelect={value => set({ vehicle: value })} />
    </> : base && <p className="ledger-editor-vehicle"><strong>{base.vehicle.name}</strong> · {base.day.split("-").reverse().join(".")} · {draft.start_time}{draft.end_time ? `–${draft.end_time}` : ""}</p>}

    <label htmlFor={`${id}-start`}>Miejsce rozpoczęcia <span>do 500 znaków</span></label>
    <input id={`${id}-start`} maxLength={500} value={draft.start_label} readOnly={!editable || busy}
      placeholder={source?.start_address ?? ""} onChange={e => set({ start_label: e.target.value })} />
    {source && <small>WEBFLEET: {source.start_address || "brak miejsca"}</small>}
    <label htmlFor={`${id}-end`}>Miejsce zakończenia <span>do 500 znaków</span></label>
    <input id={`${id}-end`} maxLength={500} value={draft.end_label} readOnly={!editable || busy}
      placeholder={source?.end_address ?? ""} onChange={e => set({ end_label: e.target.value })} />
    {source && <small>WEBFLEET: {source.end_address || "brak miejsca"}</small>}
    <label htmlFor={`${id}-distance`}>Długość przejazdu (km)</label>
    <input id={`${id}-distance`} inputMode="decimal" maxLength={13} value={draft.distance} readOnly={!editable || busy}
      placeholder={source?.distance_km != null ? String(source.distance_km).replace(".", ",") : "np. 12,5"}
      onChange={e => set({ distance: e.target.value })} />
    {source && <small>WEBFLEET: {formatDistance(source.distance_km)}. Puste pole korekty przywraca wartość źródła.</small>}

    <DriverPicker label="Kierowca (opcjonalnie)" disabled={!editable || busy} emptyLabel="Brak wskazanego kierowcy"
      selected={draft.driver} onSelect={value => set({ driver: value })} />
    {base?.driver && !base.driver.active && <small>Kierowca jest nieaktywny — pozostaje w historii wpisu.</small>}

    <label htmlFor={`${id}-purpose`}>Cel przejazdu <span>do 200 znaków</span></label>
    <input id={`${id}-purpose`} maxLength={200} value={draft.purpose} readOnly={!editable || busy}
      onChange={e => set({ purpose: e.target.value })} />
    {suggestions.length > 0 && <div role="group" aria-label="Podpowiedzi ze słownika celów" className="ledger-suggestions">
      {suggestions.map(item => <button key={item.id} type="button" className="button button-secondary" disabled={busy}
        onClick={() => set({ purpose: item.name })}>{item.name}</button>)}
    </div>}
    <label htmlFor={`${id}-description`}>Opis <span>do 2000 znaków</span></label>
    <textarea id={`${id}-description`} rows={3} maxLength={2000} value={draft.description} readOnly={!editable || busy}
      onChange={e => set({ description: e.target.value })} />

    {error && <FeedbackMessage tone="error" className="form-error"><ErrorText message={error} /></FeedbackMessage>}
    {notice && <FeedbackMessage tone="success" className="auth-notice">{notice}</FeedbackMessage>}
    {conflict && <button className="button button-secondary" type="button" disabled={busy} onClick={reload}>Wczytaj bieżącą wersję</button>}
    <div className="trip-annotation-actions">
      {editable && <button className="button button-primary" disabled={busy || conflict || (!!base && !dirty)}>
        {busy ? "Proszę czekać…" : base ? "Zapisz wpis" : "Dodaj wpis"}</button>}
      {editable && dirty && <button className="button button-secondary" type="button" disabled={busy}
        onClick={() => { setDraft(initial); setError(""); setNotice("Odrzucono niezapisane zmiany."); }}>Anuluj zmiany</button>}
      <button className="button button-secondary" type="button" disabled={busy || dirty} onClick={onClose}>Zamknij</button>
    </div>
  </form>;
}
