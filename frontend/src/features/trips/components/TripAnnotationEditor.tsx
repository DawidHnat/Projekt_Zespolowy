import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useId, useState, type FormEvent } from "react";
import { api } from "../../../shared/api/client";
import { DriverPicker } from "../../drivers/components/DriverPicker";
import { annotationDraft, annotationError, annotationValidation, type Annotation, type Trip } from "../model/annotations";
import { filterActivePurposes, type TripDictionaryEntry } from "../model/dictionary";
import { ErrorText } from "../../../shared/components/ErrorText";

const modifiedTime = (value: string) => new Intl.DateTimeFormat("pl-PL", {
  timeZone: "Europe/Warsaw", dateStyle: "short", timeStyle: "short",
}).format(new Date(value));

export type AnnotationField = "purpose" | "description" | "driver";

export function TripAnnotationEditor({ trip, canEdit, onSaved, onDirty, purposes = [], inline }: {
  inline?: { field: AnnotationField; onCancel: (refresh: boolean) => void };
  trip: Trip;
  canEdit: boolean;
  onSaved: (value: Annotation) => void;
  onDirty: (value: boolean) => void;
  purposes?: TripDictionaryEntry[];
}) {
  const id = useId();
  const [base, setBase] = useState(trip.annotation);
  const [draft, setDraft] = useState(() => annotationDraft(trip.annotation));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [latest, setLatest] = useState<Annotation | null>(null);
  const [driverName, setDriverName] = useState<string | null>(trip.annotation.driver?.display_name ?? null);
  const matchingPurposes = canEdit ? filterActivePurposes(purposes, draft.purpose) : [];
  const dirty =
    draft.purpose !== (base.purpose ?? "") ||
    draft.description !== (base.description ?? "") ||
    (draft.driver_id ?? "") !== (base.driver_id ?? "");
  useEffect(() => {
    onDirty(dirty || busy);
    return () => onDirty(false);
  }, [dirty, busy, onDirty]);
  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const validation = annotationValidation(draft);
    if (validation) { setError(validation); return; }
    if (busy || !canEdit || conflict) return;
    setBusy(true); setError(null); setNotice(null);
    try {
      const saved = await api<Annotation>(`/trips/${encodeURIComponent(trip.id)}/annotation`, {
        method: "PATCH",
        body: JSON.stringify({
          purpose: draft.purpose,
          description: draft.description,
          // An unchanged (possibly inactive) historical driver is not sent again.
          ...((draft.driver_id ?? "") !== (base.driver_id ?? "") ? { driver_id: draft.driver_id || null } : {}),
          version: base.version,
        }),
      });
      setBase(saved); setDraft(annotationDraft(saved)); setDriverName(saved.driver?.display_name ?? null); onSaved(saved);
      setNotice("Cel i opis zostały zapisane.");
    } catch (err) {
      setError(annotationError(err));
      if (err && typeof err === "object" && "code" in err && err.code === "VERSION_CONFLICT") {
        setConflict(true); setLatest(null);
      }
    } finally { setBusy(false); }
  };
  const readLatest = async () => {
    setBusy(true);
    try {
      const current = await api<Trip>(`/trips/${encodeURIComponent(trip.id)}`);
      setLatest(current.annotation);
    } catch (err) { setError(annotationError(err)); }
    finally { setBusy(false); }
  };
  const cancelInline = () => inline?.onCancel(conflict || base.version !== trip.annotation.version);
  const suggestions = canEdit && matchingPurposes.length > 0 && (
    <div role="group" aria-label="Podpowiedzi ze słownika celów" style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
      {inline && <small className="mileage-suggestions-label">Cele ze słownika</small>}
      {matchingPurposes.slice(0, 8).map(entry => (
        <button
          key={entry.id}
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => { setDraft({ ...draft, purpose: entry.name }); setNotice(null); }}
        >
          {entry.name}
        </button>
      ))}
    </div>
  );
  return (
    <form className={inline ? "trip-annotation-form mileage-inline" : "trip-annotation-form"} onSubmit={submit}
      onKeyDown={event => {
        if (inline && event.key === "Escape" && !busy && !event.nativeEvent.isComposing) {
          event.stopPropagation();
          cancelInline();
        }
      }} aria-label="Cel i opis przejazdu" aria-busy={busy}>
      {!inline && <h3>Cel i opis przejazdu</h3>}
      {!canEdit && <p>Masz dostęp tylko do odczytu.</p>}
      <div className="trip-annotation-field">
        <label htmlFor={`${id}-purpose`}>Cel przejazdu <span>do 200 znaków</span></label>
        <input autoFocus={inline?.field === "purpose"} placeholder={inline ? "Wpisz cel" : undefined}
          id={`${id}-purpose`} maxLength={200} value={draft.purpose} readOnly={!canEdit || busy}
          onChange={e => { setDraft({ ...draft, purpose: e.target.value }); setNotice(null); }} />
        {!inline && suggestions}
      </div>
      <div className="trip-annotation-field">
        <label htmlFor={`${id}-description`}>Opis przejazdu <span>do 2000 znaków</span></label>
        <textarea autoFocus={inline?.field === "description"} placeholder={inline ? "Dodaj opis" : undefined}
          id={`${id}-description`} rows={inline ? 1 : 4} maxLength={2000} value={draft.description} readOnly={!canEdit || busy}
          onChange={e => { setDraft({ ...draft, description: e.target.value }); setNotice(null); }} />
      </div>
      <DriverPicker label={inline ? "Kierowca" : "Kierowca w ewidencji (opcjonalnie)"}
        initiallyOpen={inline?.field === "driver"} disabled={!canEdit || busy}
        emptyLabel={inline ? "Brak kierowcy" : "Brak wskazanego kierowcy"}
        selected={draft.driver_id ? { id: draft.driver_id, name: driverName ?? "Wybrany kierowca" } : null}
        onSelect={value => { setDraft({ ...draft, driver_id: value?.id ?? "" }); setDriverName(value?.name ?? null); setNotice(null); }} />
      {inline && suggestions}
      {base.driver?.historical_warning && <small>{base.driver.historical_warning}</small>}
      {(!inline || (base.purpose && !draft.purpose.trim()) || (base.description && !draft.description.trim())) &&
        <small>Puste pole usuwa wcześniejszy wpis. Dane przejazdu pozostają bez zmian.</small>}
      {base.updated_at && <small>Ostatnia zmiana: {base.updated_by?.display_name ?? "Użytkownik"} · {modifiedTime(base.updated_at)}</small>}
      {error && <FeedbackMessage tone="error" className="form-error"><ErrorText message={error} /></FeedbackMessage>}
      {notice && <FeedbackMessage tone="success" className="auth-notice">{notice}</FeedbackMessage>}
      {conflict && <section className="trip-conflict" aria-label="Konflikt edycji">
        <button className="button button-secondary" type="button" onClick={readLatest} disabled={busy}>Sprawdź bieżącą wersję</button>
        {latest && <>
          <h4>Bieżąca wersja w bazie</h4>
          <dl><dt>Cel</dt><dd>{latest.purpose || "Brak celu"}</dd><dt>Opis</dt><dd>{latest.description || "Brak opisu"}</dd></dl>
          <small>{latest.updated_by?.display_name} · {latest.updated_at && modifiedTime(latest.updated_at)}</small>
          <p>Porównaj ją ze swoim tekstem powyżej. Możesz go poprawić przed zapisem.</p>
          <button className="button button-secondary" type="button" disabled={busy} onClick={() => {
            setBase(latest); setLatest(null); setConflict(false); setError(null);
            setNotice("Zachowano Twój tekst. Przejrzyj go i zapisz, aby zastąpić bieżącą wersję.");
          }}>Kontynuuj z moim tekstem</button>
        </>}
      </section>}
      {canEdit && <div className="trip-annotation-actions">
        {inline && dirty && <small>Zapisz lub anuluj zmiany przed wyborem innego przejazdu.</small>}
        <button className="button button-primary" disabled={!dirty || busy || conflict}>{busy ? "Proszę czekać…" : inline ? "Zapisz zmiany" : "Zapisz cel i opis"}</button>
        <button className="button button-secondary" type="button" disabled={busy || (!inline && !dirty)} onClick={() => {
          if (inline) { cancelInline(); return; }
          const value = latest ?? base;
          setBase(value); setDraft(annotationDraft(value)); setDriverName(value.driver?.display_name ?? null); onSaved(value);
          setConflict(false); setLatest(null); setError(null); setNotice("Odrzucono niezapisane zmiany.");
        }}>{inline && !dirty ? "Zamknij" : "Anuluj zmiany"}</button>
      </div>}
    </form>
  );
}
