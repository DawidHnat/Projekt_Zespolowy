// SCRUM-92: repairs, tyres, other work and oil changes of one vehicle, with their costs.
import { useEffect, useLayoutEffect, useId, useRef, useState, type FormEvent } from "react";
import { Archive, Download, FilePlus2, Plus, RefreshCw, Trash2, Undo2, Wrench } from "lucide-react";
import { api, apiResponse, ApiError } from "../../../shared/api/client";
import type { MaintenanceAttachment, MaintenanceEntry, MaintenanceEntryList } from "../../../shared/api/generated/contracts";
import { withErrorReference } from "../../../shared/api/error-reference";
import { DatePicker } from "../../../shared/components/DatePicker";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { ListPagination } from "../../../shared/components/ListPagination";
import { useAuth } from "../../auth/AuthProvider";
import { documentAccept, documentFileError, documentStatus, formatFileSize, uploadName } from "../../fleet/model/vehicle-documents";
import { warsawDay } from "../../trips/model/trip-day";
import { rowDay } from "../../trips/model/mileage-row";
import {
  CATEGORY_LABELS, CURRENCIES, EDITABLE_CATEGORIES, draftError, draftFromEntry, emptyDraft, entryBody, formatMoney,
  historyErrorMessage, periodRange, type Category, type EntryDraft,
} from "../model/history";
import "./service.css";

const MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"];
const km = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 1 });

function failure(error: unknown, fallback: string) {
  return error instanceof ApiError ? historyErrorMessage(error.code, withErrorReference(fallback, error)) : withErrorReference(fallback, error);
}

function EntryForm({ vehicleId, entry, today, onSaved, onCancel, onDirty }: {
  vehicleId: string; entry: MaintenanceEntry | null; today: string;
  onSaved: (entry: MaintenanceEntry, created: boolean) => void; onCancel: () => void; onDirty: (value: boolean) => void;
}) {
  const id = useId();
  const [base, setBase] = useState(entry);
  const [initial, setInitial] = useState(() => (entry ? draftFromEntry(entry) : emptyDraft(today)));
  const [draft, setDraft] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const oil = base?.category === "oil";
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial);
  const set = (patch: Partial<EntryDraft>) => setDraft(current => ({ ...current, ...patch }));
  useLayoutEffect(() => { onDirty(dirty || busy); return () => onDirty(false); }, [dirty, busy, onDirty]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const problem = draftError(draft, today);
    if (problem) { setError(problem); return; }
    if (busy || conflict || (base && !dirty)) return;
    setBusy(true); setError("");
    try {
      const body = entryBody(draft, base ? initial : null, oil);
      const saved = await api<MaintenanceEntry>(base ? `/maintenance/entries/${encodeURIComponent(base.id)}` : "/maintenance/entries", {
        method: base ? "PATCH" : "POST",
        body: JSON.stringify(base ? { ...body, version: base.version } : { ...body, vehicle_id: vehicleId }),
      });
      const next = draftFromEntry(saved);
      setBase(saved); setInitial(next); setDraft(next);
      onSaved(saved, !base);
    } catch (err) {
      setError(failure(err, "Nie można zapisać wpisu."));
      if (err instanceof ApiError && err.code === "VERSION_CONFLICT") setConflict(true);
    } finally { setBusy(false); }
  };

  const reload = async () => {
    if (!base) return;
    setBusy(true);
    try {
      const list = await api<MaintenanceEntryList>(`/maintenance/entries?${new URLSearchParams({
        vehicle_id: vehicleId, from_day: base.performed_day, through: base.performed_day, page_size: "100",
      })}`);
      const current = list.items.find(item => item.id === base.id);
      if (!current) { setError(historyErrorMessage("NOT_FOUND", "")); return; }
      const next = draftFromEntry(current);
      // Changed fields stay; untouched ones take the current values.
      setDraft(Object.fromEntries(Object.keys(next).map(key => {
        const name = key as keyof EntryDraft;
        return [name, draft[name] === initial[name] ? next[name] : draft[name]];
      })) as EntryDraft);
      setBase(current); setInitial(next); setConflict(false); setError("");
    } catch (err) { setError(failure(err, "Nie można wczytać bieżącej wersji.")); }
    finally { setBusy(false); }
  };

  return <form className="service-form maintenance-form" onSubmit={submit} aria-label={base ? "Edycja wpisu serwisowego" : "Nowy wpis serwisowy"} aria-busy={busy}>
    <h4>{base ? "Popraw wpis" : "Nowy wpis"}</h4>
    {oil && <p className="maintenance-note">Data i przebieg wymiany oleju pochodzą z modułu Serwis. Tu dodasz koszt, warsztat i dokumenty.</p>}
    <div className="maintenance-form-row">
      <label>Kategoria
        <select value={draft.category} disabled={oil || busy} onChange={e => set({ category: e.target.value as Category })}>
          {(oil ? ["oil" as const] : EDITABLE_CATEGORIES).map(value => <option key={value} value={value}>{CATEGORY_LABELS[value]}</option>)}
        </select></label>
      <div className="maintenance-date"><span id={`${id}-day`}>Data wykonania</span>
        <DatePicker label="Data wykonania" value={draft.performed_day} required maxDate={today} disabled={oil || busy}
          onChange={value => value && set({ performed_day: value })} /></div>
      <label>Przebieg (km, opcjonalnie)
        <input inputMode="decimal" value={draft.odometer} disabled={oil || busy} onChange={e => set({ odometer: e.target.value })} /></label>
    </div>
    <label htmlFor={`${id}-description`}>Opis wykonanej pracy</label>
    <textarea id={`${id}-description`} rows={3} maxLength={2000} value={draft.description} disabled={busy}
      onChange={e => set({ description: e.target.value })} />
    <div className="maintenance-form-row">
      <label>Warsztat (opcjonalnie)
        <input maxLength={200} value={draft.workshop} disabled={busy} onChange={e => set({ workshop: e.target.value })} /></label>
      <label>Kwota (opcjonalnie)
        <input inputMode="decimal" placeholder="np. 450,50" value={draft.amount} disabled={busy} onChange={e => set({ amount: e.target.value })} /></label>
      <label>Waluta
        <select value={draft.currency} disabled={busy} onChange={e => set({ currency: e.target.value })}>
          {CURRENCIES.map(code => <option key={code} value={code}>{code}</option>)}
        </select></label>
    </div>
    <small>Kwoty w różnych walutach są sumowane osobno, bez przeliczania.</small>
    {error && <FeedbackMessage tone="error" className="form-error"><ErrorText message={error} /></FeedbackMessage>}
    {conflict && <button type="button" className="button button-secondary" disabled={busy} onClick={() => void reload()}>Wczytaj bieżącą wersję</button>}
    <div className="service-actions">
      <button className="button button-primary" disabled={busy || conflict || (!!base && !dirty)}>{busy ? "Proszę czekać…" : base ? "Zapisz zmiany" : "Dodaj wpis"}</button>
      <button className="button button-secondary" type="button" disabled={busy} onClick={() => { if (!dirty || window.confirm("Odrzucić niezapisane zmiany?")) onCancel(); }}>Anuluj</button>
    </div>
  </form>;
}

function Attachments({ entry, canEdit, limits, onChanged }: {
  entry: MaintenanceEntry; canEdit: boolean; limits: MaintenanceEntryList["limits"]; onChanged: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const base = `/maintenance/entries/${encodeURIComponent(entry.id)}/attachments`;
  const full = entry.attachments.length >= limits.max_files_per_entry;
  const editable = canEdit && !entry.archived;
  const upload = async (file: File | undefined) => {
    if (!file) return;
    const problem = documentFileError(file, { max_file_bytes: limits.max_file_bytes, max_files_per_kind: limits.max_files_per_entry });
    if (problem) { setError(problem); return; }
    setBusy("upload"); setError("");
    const body = new FormData();
    body.append("file", file, uploadName(file.name));
    try { await api<MaintenanceAttachment>(base, { method: "POST", body }); onChanged(); }
    catch (err) { setError(failure(err, "Nie udało się wysłać pliku.")); }
    finally { setBusy(""); if (input.current) input.current.value = ""; }
  };
  const download = async (item: MaintenanceAttachment) => {
    setBusy(item.id); setError("");
    try {
      const blob = await (await apiResponse(`${base}/${item.id}/content`)).blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = item.name; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) { setError(failure(err, "Nie udało się pobrać pliku.")); }
    finally { setBusy(""); }
  };
  const remove = async (item: MaintenanceAttachment) => {
    if (!window.confirm(`Usunąć plik „${item.name}”?`)) return;
    setBusy(item.id); setError("");
    try { await api(`${base}/${item.id}`, { method: "DELETE" }); onChanged(); }
    catch (err) { setError(failure(err, "Nie udało się usunąć pliku.")); }
    finally { setBusy(""); }
  };
  if (!entry.attachments.length && !editable) return null;
  return <div className="maintenance-files">
    {entry.attachments.length > 0 && <ul aria-label={`Dokumenty wpisu: ${entry.description}`}>
      {entry.attachments.map(item => <li key={item.id}>
        <span>{item.name} <small>{formatFileSize(item.size_bytes)} · {documentStatus(item)}</small></span>
        {item.available && <button type="button" className="icon-button" disabled={!!busy} aria-label={`Pobierz: ${item.name}`}
          onClick={() => void download(item)}><Download size={16} aria-hidden="true" /></button>}
        {editable && <button type="button" className="icon-button" disabled={!!busy} aria-label={`Usuń plik: ${item.name}`}
          onClick={() => void remove(item)}><Trash2 size={16} aria-hidden="true" /></button>}
      </li>)}
    </ul>}
    {editable && <label className={`button button-secondary maintenance-upload${full || busy ? " is-disabled" : ""}`}>
      <FilePlus2 size={14} aria-hidden="true" /> Dodaj fakturę lub dokument
      <input ref={input} type="file" accept={documentAccept} disabled={full || !!busy} className="sr-only"
        aria-label={`Dodaj fakturę lub dokument do wpisu: ${entry.description}`} onChange={e => void upload(e.target.files?.[0])} />
    </label>}
    {editable && <small>PDF, JPG lub PNG, do {formatFileSize(limits.max_file_bytes)}. Pliki: {entry.attachments.length} z {limits.max_files_per_entry}.</small>}
    {error && <FeedbackMessage tone="error" className="form-error"><ErrorText message={error} /></FeedbackMessage>}
  </div>;
}

export function MaintenanceHistory({ vehicleId, vehicleArchived, onUnsaved }: {
  vehicleId: string; vehicleArchived: boolean; onUnsaved: (value: boolean) => void;
}) {
  const { user } = useAuth();
  const canEdit = (user?.role === "editor" || user?.role === "admin") && !vehicleArchived;
  const today = warsawDay();
  const [year, setYear] = useState(Number(today.slice(0, 4)));
  const [month, setMonth] = useState<number | null>(null);
  const [category, setCategory] = useState<Category | "">("");
  const [archivedView, setArchivedView] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [result, setResult] = useState<{ key: string; data: MaintenanceEntryList } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [revision, setRevision] = useState(0);
  const [editing, setEditing] = useState<MaintenanceEntry | "new" | null>(null);
  const [archiving, setArchiving] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [dirty, setDirty] = useState(false);
  useLayoutEffect(() => { onUnsaved(dirty); return () => onUnsaved(false); }, [dirty, onUnsaved]);
  const range = periodRange(year, month);
  const params = new URLSearchParams({ vehicle_id: vehicleId, from_day: range.from, through: range.through, page: String(page), page_size: String(pageSize) });
  if (category) params.set("category", category);
  if (archivedView) params.set("archived", "true");
  const key = params.toString();
  const data = result?.key === key ? result.data : null;

  useEffect(() => {
    const request = new AbortController();
    setLoading(true); setError("");
    api<MaintenanceEntryList>(`/maintenance/entries?${key}`, { signal: request.signal })
      .then(value => { if (!request.signal.aborted) setResult({ key, data: value }); })
      .catch(err => { if (!request.signal.aborted) setError(failure(err, "Nie można pobrać historii serwisu.")); })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [key, revision]);

  const refresh = () => setRevision(value => value + 1);
  const filter = (apply: () => void) => { setEditing(null); setArchiving(null); setNotice(""); setPage(1); apply(); };
  const setArchived = async (entry: MaintenanceEntry, archive: boolean) => {
    setNotice(""); setError("");
    try {
      await api<MaintenanceEntry>(`/maintenance/entries/${encodeURIComponent(entry.id)}/${archive ? "archive" : "restore"}`, {
        method: "POST", body: JSON.stringify({ version: entry.version, ...(archive ? { reason: reason.trim() } : {}) }),
      });
      setArchiving(null); setReason("");
      setNotice(archive ? "Wpis przeniesiono do archiwum. Nie liczy się do sum." : "Wpis przywrócono.");
      refresh();
    } catch (err) { setError(failure(err, "Nie można zmienić stanu wpisu.")); }
  };
  const years = Array.from({ length: 6 }, (_, index) => Number(today.slice(0, 4)) - index);
  const periodLabel = month ? `${MONTHS[month - 1]} ${year}` : `rok ${year}`;

  return <section className="maintenance-history" aria-label="Naprawy, opony i koszty utrzymania">
    <header className="service-heading">
      <h3><Wrench size={17} aria-hidden="true" /> Naprawy, opony i koszty</h3>
      {canEdit && !archivedView && <button type="button" className="button button-primary" disabled={dirty}
        onClick={() => { setNotice(""); setEditing("new"); }}><Plus size={14} aria-hidden="true" /> Dodaj wpis</button>}
    </header>
    <div className="service-controls maintenance-filters">
      <label>Rok <select value={year} disabled={dirty} onChange={e => filter(() => setYear(Number(e.target.value)))}>
        {years.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      <label>Miesiąc <select value={month ?? ""} disabled={dirty} onChange={e => filter(() => setMonth(e.target.value ? Number(e.target.value) : null))}>
        <option value="">Cały rok</option>
        {MONTHS.map((name, index) => <option key={name} value={index + 1}>{name}</option>)}</select></label>
      <label>Kategoria <select value={category} disabled={dirty} onChange={e => filter(() => setCategory(e.target.value as Category | ""))}>
        <option value="">Wszystkie</option>
        {(Object.keys(CATEGORY_LABELS) as Category[]).map(value => <option key={value} value={value}>{CATEGORY_LABELS[value]}</option>)}</select></label>
      <label className="maintenance-check"><input type="checkbox" checked={archivedView} disabled={dirty}
        onChange={e => filter(() => setArchivedView(e.target.checked))} /> Pokaż archiwum</label>
    </div>
    {editing === "new" && <EntryForm vehicleId={vehicleId} entry={null} today={today} onDirty={setDirty}
      onCancel={() => setEditing(null)} onSaved={() => { setEditing(null); setNotice("Dodano wpis serwisowy."); refresh(); }} />}
    {loading && <FeedbackMessage tone="info">Pobieranie historii serwisu…</FeedbackMessage>}
    {error && <FeedbackMessage tone="error"><p><ErrorText message={error} /></p>
      <button type="button" className="button button-secondary" onClick={refresh}><RefreshCw size={14} aria-hidden="true" /> Ponów</button></FeedbackMessage>}
    {notice && <FeedbackMessage tone="success">{notice}</FeedbackMessage>}
    {data && <>
      {!archivedView && <div className="maintenance-summary" aria-label={`Koszty: ${periodLabel}`}>
        <strong>Koszty · {periodLabel}</strong>
        {data.totals.length
          ? <ul>{data.totals.map(total => <li key={total.currency}><span>{formatMoney(total.amount, total.currency)}</span>
            <small>{total.entries} {total.entries === 1 ? "wpis" : "wpisy"}</small></li>)}</ul>
          : <p>Brak kosztów w tym okresie.</p>}
        {data.without_cost > 0 && <small>Bez podanej kwoty: {data.without_cost} — nie są liczone jako zero.</small>}
        {!month && data.months.length > 0 && <details>
          <summary>Koszty według miesięcy</summary>
          <table className="maintenance-months" aria-label="Koszty według miesięcy">
            <thead><tr><th scope="col">Miesiąc</th><th scope="col">Kwota</th></tr></thead>
            <tbody>{data.months.map(row => <tr key={`${row.month}-${row.currency}`}>
              <th scope="row">{MONTHS[Number(row.month.slice(5)) - 1]}</th><td>{formatMoney(row.amount, row.currency)}</td></tr>)}</tbody>
          </table>
        </details>}
      </div>}
      {!data.total && <EmptyState icon={Wrench} title={archivedView ? "Brak wpisów w archiwum" : "Brak wpisów w tym okresie"}
        description={canEdit && !archivedView ? "Dodaj naprawę, wymianę opon lub inny wpis z kosztem." : "Zmień okres lub kategorię."} />}
      {data.items.length > 0 && <ul className="service-list maintenance-list" aria-label="Wpisy serwisowe">
        {data.items.map(entry => {
          const day = rowDay(entry.performed_day);
          return <li key={entry.id} aria-label={`${CATEGORY_LABELS[entry.category]}, ${day?.date ?? entry.performed_day}`}>
            {editing !== "new" && editing?.id === entry.id
              ? <EntryForm vehicleId={vehicleId} entry={entry} today={today} onDirty={setDirty} onCancel={() => setEditing(null)}
                onSaved={() => { setEditing(null); setNotice("Zapisano zmiany wpisu."); refresh(); }} />
              : <>
                <div className="maintenance-row">
                  <span className="maintenance-badge" data-category={entry.category}>{CATEGORY_LABELS[entry.category]}</span>
                  <strong>{day?.date ?? entry.performed_day}</strong>
                  {entry.odometer_km !== null && <span>{km.format(entry.odometer_km)} km</span>}
                  <strong className="maintenance-amount">{entry.amount && entry.currency ? formatMoney(entry.amount, entry.currency) : "Brak kwoty"}</strong>
                </div>
                <p>{entry.description}</p>
                <details>
                  <summary>Szczegóły i dokumenty</summary>
                  <div className="maintenance-entry-body">
                    {entry.workshop && <small>Warsztat: {entry.workshop}</small>}
                    {entry.category === "oil" && <small>Z modułu Serwis (potwierdzona wymiana oleju).</small>}
                    {entry.archived && <small className="service-warning">W archiwum{entry.archived.reason ? `: ${entry.archived.reason}` : ""}</small>}
                    <small className="maintenance-meta">Zmienione: {entry.updated_by ?? "—"}</small>
                    {data && <Attachments entry={entry} canEdit={canEdit} limits={data.limits} onChanged={refresh} />}
                    {canEdit && <div className="service-actions">
                      {!entry.archived && <button type="button" className="button button-secondary" disabled={dirty} onClick={() => { setNotice(""); setEditing(entry); }}>Edytuj</button>}
                      {!entry.archived && entry.category !== "oil" && <button type="button" className="button button-secondary" disabled={dirty}
                        onClick={() => { setArchiving(entry.id); setReason(""); }}><Archive size={14} aria-hidden="true" /> Archiwizuj</button>}
                      {entry.archived && <button type="button" className="button button-secondary" onClick={() => void setArchived(entry, false)}>
                        <Undo2 size={14} aria-hidden="true" /> Przywróć</button>}
                    </div>}
                    {archiving === entry.id && <form className="service-form maintenance-archive" aria-label="Archiwizacja wpisu" onSubmit={event => {
                      event.preventDefault();
                      if (!reason.trim()) { setError(historyErrorMessage("REASON_REQUIRED", "")); return; }
                      void setArchived(entry, true);
                    }}>
                      <label>Powód archiwizacji <input maxLength={500} value={reason} onChange={e => setReason(e.target.value)} placeholder="np. duplikat faktury" /></label>
                      <small>Wpis zostaje w historii zmian i można go przywrócić; nie liczy się do sum.</small>
                      <div className="service-actions">
                        <button className="button button-primary">Przenieś do archiwum</button>
                        <button type="button" className="button button-secondary" onClick={() => setArchiving(null)}>Anuluj</button>
                      </div>
                    </form>}
                  </div>
                </details>
              </>}
          </li>;
        })}
      </ul>}
      {data.total > 0 && <ListPagination page={page} pageSize={pageSize} total={data.total} loading={loading || dirty}
        label="Wpisy serwisowe" onPage={setPage} onPageSize={size => filter(() => setPageSize(size))} />}
    </>}
  </section>;
}
