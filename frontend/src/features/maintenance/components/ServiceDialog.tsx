import { Dialog, DialogHeader } from "../../../shared/components/Dialog";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import type { OilService, OilHistory, OilMutationResult } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { ErrorText } from "../../../shared/components/ErrorText";
import { ListPagination } from "../../../shared/components/ListPagination";
import { warsawDay } from "../../trips/model/trip-day";
import { trapDialogFocus } from "../../../shared/components/dialog-focus";
import { day, number, quantity, timestamp, warningLabel } from "./service-format";

export function ServiceDialog({ item, mode, onClose, onSaved }: { item: OilService; mode: "interval" | "change" | "history"; onClose: () => void; onSaved: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const firstInput = useRef<HTMLInputElement>(null);
  const [current, setCurrent] = useState(item);
  const [km, setKm] = useState(mode === "interval" ? String(item.interval_km) : item.current_odometer_km === null ? "" : String(item.current_odometer_km));
  const [days, setDays] = useState(String(item.interval_days));
  const [performed, setPerformed] = useState(warsawDay());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState(false);
  const [history, setHistory] = useState<OilHistory | null>(null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [revision, setRevision] = useState(0);
  const write = useRef<AbortController | null>(null);
  const attempt = useRef<{ content: string; id: string } | null>(null);
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal();
    firstInput.current?.focus();
    return () => { write.current?.abort(); node?.close(); };
  }, []);
  useEffect(() => {
    if (mode !== "history") return;
    const controller = new AbortController(); setHistory(null); setError(null);
    api<OilHistory>(`/maintenance/oil/${item.vehicle_id}/history?page=${page}&page_size=${size}`, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setHistory(data); })
      .catch(err => { if (!controller.signal.aborted) setError(withErrorReference("Nie udało się pobrać historii.", err)); });
    return () => controller.abort();
  }, [mode, item.vehicle_id, page, size, revision]);
  const reload = async () => {
    if (busy) return;
    const controller = new AbortController(); write.current = controller; setBusy(true);
    try {
      const data = await api<OilService>(`/maintenance/oil/${item.vehicle_id}`, { signal: controller.signal });
      if (!controller.signal.aborted) { setCurrent(data); setConflict(false); setError(null); setNotice(true); attempt.current = null; }
    } catch (err) { if (!controller.signal.aborted) setError(withErrorReference("Nie odczytano aktualnego stanu. Szkic pozostał.", err)); }
    finally { write.current = null; if (!controller.signal.aborted) setBusy(false); }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || write.current || conflict) return;
    const content = JSON.stringify(mode === "interval" ? { version: current.version, interval_km: Number(km), interval_days: Number(days) } : { version: current.version, performed_day: performed, odometer_km: Number(km), scope: "oil" });
    if (attempt.current?.content !== content) attempt.current = { content, id: crypto.randomUUID() };
    const controller = new AbortController(); write.current = controller;
    setBusy(true); setError(null);
    try {
      await api<OilMutationResult>(`/maintenance/oil/${item.vehicle_id}/${mode === "interval" ? "interval" : "changes"}`, { method: mode === "interval" ? "PUT" : "POST", signal: controller.signal, body: JSON.stringify({ ...JSON.parse(content), request_id: attempt.current.id }) });
      if (!controller.signal.aborted) onSaved();
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.code === "OIL_VERSION_CONFLICT") { setConflict(true); setError("Inna osoba zmieniła serwis. Odczytaj aktualny stan, sprawdź różnice i ponów zapis. Szkic zachowano."); }
      else if (err instanceof ApiError && err.code === "OIL_DUPLICATE_DAY") setError("W tym dniu zapisano już wymianę oleju. Sprawdź historię lub wybierz właściwą datę.");
      else if (err instanceof ApiError && err.code === "OIL_INVALID_HISTORY") setError("Sprawdź datę i przebieg względem wcześniejszych i późniejszych wymian. Data nie może być przyszła.");
      else setError(withErrorReference("Nie potwierdzono zapisu. Sprawdź dodatnie interwały i przebieg (jedno miejsce po przecinku). Ponowienie tych samych danych jest bezpieczne. Szkic zachowano.", err));
    } finally { write.current = null; if (!controller.signal.aborted) setBusy(false); }
  };
  const title = mode === "interval" ? "Ustaw interwał" : mode === "change" ? "Potwierdź wymianę oleju" : "Historia wymian oleju";
  return <Dialog ref={dialog} className="service-dialog" aria-labelledby="service-dialog-title" onKeyDown={trapDialogFocus} onCancel={event => { if (busy) event.preventDefault(); else onClose(); }}>
    <DialogHeader id="service-dialog-title" title={title} disabled={busy} onClose={onClose} />
    <p>{item.name}{item.license_plate ? ` · ${item.license_plate}` : ""}</p>
    {error && <p role="alert"><ErrorText message={error} /></p>}
    {mode === "history" ? <>
      {!history && !error && <p role="status">Pobieranie historii…</p>}
      {error && <button className="button button-secondary" onClick={() => setRevision(v => v + 1)}>Ponów odczyt historii</button>}
      {history && (history.items.length ? <ol className="service-history">{history.items.map(entry => <li key={entry.id}><strong>{day(entry.performed_day)} · {number(entry.odometer_km)} km</strong><p>Zakres: olej · {entry.author}</p><p>Wpisano: {timestamp(entry.recorded_at)} (czas polski)</p></li>)}</ol> : <p>Brak zapisanych wymian. Uzupełnij rzeczywistą datę i przebieg pierwszej wymiany.</p>)}
      {history && <ListPagination label="Historia serwisu" page={page} pageSize={size} total={history.total} loading={false} onPage={setPage} onPageSize={value => { setSize(value); setPage(1); }} />}
      <button className="button button-secondary" onClick={onClose}>Zamknij historię</button>
    </> : <form onSubmit={submit} aria-label={title} className="service-form">
      <p>Aktualna podstawa: {day(current.last_service_day)} · {quantity(current.last_service_odometer_km, "km")}. Interwał: {number(current.interval_km)} km / {current.interval_days} dni.</p>
      {notice && <p role="status">Wczytano aktualny stan. Sprawdź go powyżej — Twój szkic pozostał w polach.</p>}
      {mode === "interval" ? <>
        <label>Interwał kilometrów<input ref={firstInput} type="number" min="0.1" max="9999999999999.9" step="0.1" required value={km} disabled={busy} onChange={e => setKm(e.target.value)} /></label>
        <label>Interwał dni<input type="number" min="1" max="36500" step="1" required value={days} disabled={busy} onChange={e => setDays(e.target.value)} /></label>
        <p>Zmiana limitów przelicza termin od ostatniej faktycznej wymiany i zachowuje historię.</p>
      </> : <>
        <div><span>Data wykonania wymiany</span><DatePicker label="Data wykonania wymiany" value={performed} onChange={setPerformed} minDate="1900-01-01" maxDate={warsawDay()} required disabled={busy} /></div>
        <label>Przebieg przy wymianie (km)<input ref={firstInput} type="number" min="0" max="9999999999999.9" step="0.1" required value={km} disabled={busy} onChange={e => setKm(e.target.value)} /></label>
        <p>Zakres: wymiana oleju.</p>
        <p>Podpowiedź z API: {quantity(current.current_odometer_km, "km")} · {timestamp(current.observed_at)} (czas polski). Wpisz rzeczywisty przebieg z dnia serwisu; może być niższy od obecnego.</p>
        {current.odometer_warning && <p className="service-warning">{warningLabel[current.odometer_warning]}. Możesz wpisać rzeczywisty przebieg ręcznie, również większy od starego odczytu.</p>}
        <p>Data wykonania jest oddzielona od czasu wpisania. Ten formularz nie zmienia pomiaru WEBFLEET.</p>
      </>}
      {conflict && <button type="button" className="button button-secondary" disabled={busy} onClick={() => void reload()}>Odczytaj aktualny stan i zachowaj szkic</button>}
      <div className="service-actions"><button className="button button-primary" type="submit" disabled={busy || conflict}>{busy ? "Zapisywanie…" : "Zapisz serwis"}</button><button type="button" className="button button-secondary" disabled={busy} onClick={onClose}>Anuluj</button></div>
    </form>}
  </Dialog>;
}
