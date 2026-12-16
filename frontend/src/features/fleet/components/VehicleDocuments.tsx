import { useEffect, useLayoutEffect, useId, useRef, useState, type FormEvent } from "react";
import { ChevronDown, Download, RefreshCw, Trash2, Upload } from "lucide-react";
import { api, apiResponse, ApiError } from "../../../shared/api/client";
import type { VehicleDocumentItem, VehicleDocumentsState } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { displayCalendarDate } from "../../../shared/components/calendar-date";
import { useAuth } from "../../auth/AuthProvider";
import { warsawDay } from "../../trips/model/trip-day";
import { useFleet } from "../model/FleetProvider";
import type { Vehicle } from "../model/types";
import {
  documentAccept, documentErrorMessage, documentFileError, documentStatus, documentTypeLabel,
  formatFileSize, replacementErrorMessage, termState, uploadName, type DocumentKind,
} from "../model/vehicle-documents";

const sections = [
  { kind: "inspection", title: "Badanie techniczne", field: "inspection_due_on", term: "Następne badanie techniczne" },
  { kind: "insurance", title: "Polisa", field: "insurance_due_on", term: "OC ważne do" },
] as const;
type Field = typeof sections[number]["field"];
type Pending =
  | { type: "delete"; item: VehicleDocumentItem }
  | { type: "replace"; item: VehicleDocumentItem; file: File };
type Draft = { version: number; values: Record<Field, string> };

const reason = (failure: unknown, fallback: string) => failure instanceof ApiError
  ? documentErrorMessage(failure.code, fallback) : fallback;

export function VehicleDocuments({ vehicle, onUnsaved }: {
  vehicle: Vehicle;
  onUnsaved: (value: boolean) => void;
}) {
  const { user } = useAuth();
  const fleet = useFleet();
  const id = useId();
  const [data, setData] = useState<VehicleDocumentsState | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [revision, setRevision] = useState(0);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [conflict, setConflict] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<{ place: "dates" | DocumentKind; text: string } | null>(null);
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const mounted = useRef(true);
  const path = `/fleet/vehicles/${encodeURIComponent(vehicle.id)}/documents`;
  const editable = (user?.role === "admin" || user?.role === "editor") && !vehicle.archived;
  const changed = !!draft && !!data && sections.some(({ field }) => draft.values[field] !== (data[field] ?? ""));
  const unsaved = changed || pending?.type === "replace" || (!!busy && !busy.startsWith("download"));

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  useLayoutEffect(() => {
    onUnsaved(unsaved);
    return () => onUnsaved(false);
  }, [unsaved, onUnsaved]);
  useEffect(() => {
    const controller = new AbortController();
    setLoadError(false);
    api<VehicleDocumentsState>(path, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(() => { if (!controller.signal.aborted) setLoadError(true); });
    return () => controller.abort();
  }, [path, revision]);

  const start = (name: string) => { setBusy(name); setError(null); setNotice(""); };

  const saveDates = async (event: FormEvent) => {
    event.preventDefault();
    if (!draft || !data || !changed || busy || conflict) return;
    start("dates");
    const body = Object.fromEntries(sections
      .filter(({ field }) => draft.values[field] !== (data[field] ?? ""))
      .map(({ field }) => [field, draft.values[field] || null]));
    try {
      const saved = await api<VehicleDocumentsState>(`${path}/dates`, {
        method: "PATCH",
        body: JSON.stringify({ ...body, card_version: draft.version }),
      });
      // The vehicle card edits the same fields and version, so it must be read again.
      fleet.refresh();
      if (!mounted.current) return;
      setData(saved);
      setDraft(null);
      setNotice("Zapisano terminy.");
    } catch (failure) {
      if (!mounted.current) return;
      setConflict(failure instanceof ApiError && failure.code === "VERSION_CONFLICT");
      setError({ place: "dates", text: reason(failure, "Nie udało się zapisać terminów. Spróbuj ponownie.") });
    } finally {
      if (mounted.current) setBusy("");
    }
  };

  const readLatest = async () => {
    start("dates");
    try {
      const latest = await api<VehicleDocumentsState>(path);
      if (!mounted.current) return;
      setData(latest);
      setDraft(current => current && { ...current, version: latest.card_version });
      setConflict(false);
      setNotice("Wczytano aktualne dane. Twoje terminy zostały w formularzu — sprawdź je przed zapisem.");
    } catch {
      if (mounted.current) setError({ place: "dates", text: "Nie udało się wczytać aktualnych danych. Twój szkic pozostał." });
    } finally {
      if (mounted.current) setBusy("");
    }
  };

  const send = async (kind: DocumentKind, file: File, replaced?: VehicleDocumentItem) => {
    if (busy) return;
    start(`upload-${kind}`);
    const body = new FormData();
    if (!replaced) body.append("kind", kind);
    body.append("file", file, uploadName(file.name));
    try {
      const saved = await api<VehicleDocumentItem>(replaced ? `${path}/${replaced.id}` : path, {
        method: replaced ? "PUT" : "POST", body,
      });
      if (!mounted.current) return;
      setData(current => current && {
        ...current,
        items: replaced
          ? current.items.map(item => item.id === saved.id ? saved : item)
          : [...current.items, saved],
      });
      setPending(null);
      setNotice(`${replaced ? "Zastąpiono" : "Dodano"} plik „${saved.name}”. ${saved.available ? "" : documentStatus(saved)}`.trim());
    } catch (failure) {
      if (!mounted.current) return;
      setPending(null);
      setError({ place: kind, text: replaced
        ? replacementErrorMessage(failure instanceof ApiError ? failure.code : undefined)
        : reason(failure, "Nie udało się wysłać pliku. Spróbuj ponownie.") });
      // The server may have changed the list before the response was lost.
      setRevision(value => value + 1);
    } finally {
      if (mounted.current) setBusy("");
    }
  };

  const remove = async (item: VehicleDocumentItem) => {
    if (busy) return;
    start(`delete-${item.id}`);
    try {
      await api(`${path}/${item.id}`, { method: "DELETE" });
      if (!mounted.current) return;
      setData(current => current && { ...current, items: current.items.filter(other => other.id !== item.id) });
      setNotice(`Usunięto plik „${item.name}”.`);
    } catch (failure) {
      if (mounted.current) setError({ place: item.kind, text: reason(failure, "Nie udało się usunąć pliku. Spróbuj ponownie.") });
    } finally {
      if (mounted.current) { setPending(null); setBusy(""); }
    }
  };

  const download = async (item: VehicleDocumentItem) => {
    if (busy) return;
    start(`download-${item.id}`);
    try {
      const blob = await (await apiResponse(`${path}/${item.id}/content`)).blob();
      if (!mounted.current) return;
      // A short-lived object URL: the scan never gets a public address or browser storage.
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = item.name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {
      if (mounted.current) setError({ place: item.kind, text: reason(failure, "Nie udało się pobrać pliku. Spróbuj ponownie.") });
    } finally {
      if (mounted.current) setBusy("");
    }
  };

  const choose = (kind: DocumentKind, file: File | undefined, replaced?: VehicleDocumentItem) => {
    if (!file || !data || busy) return;
    const text = documentFileError(file, data.limits);
    setNotice("");
    setError(text ? { place: kind, text } : null);
    if (text) return;
    if (replaced) setPending({ type: "replace", item: replaced, file });
    else void send(kind, file);
  };

  if (!data) return loadError
    ? <div role="alert"><p>Nie można pobrać dokumentów pojazdu.</p>
      <button type="button" className="button button-secondary" onClick={() => setRevision(value => value + 1)}>Spróbuj ponownie</button></div>
    : <p role="status">Pobieranie dokumentów…</p>;

  const today = warsawDay();
  const alert = (place: "dates" | DocumentKind) => error?.place === place &&
    <p className="form-error" role="alert">{error.text}</p>;

  return <div className="vehicle-documents">
    <header className="service-heading">
      <h3>Badanie techniczne i polisa</h3>
      {!draft && editable && <button type="button" className="button button-secondary" disabled={!!busy} onClick={() => {
        setNotice(""); setError(null);
        setDraft({ version: data.card_version, values: {
          inspection_due_on: data.inspection_due_on ?? "", insurance_due_on: data.insurance_due_on ?? "",
        } });
      }}>Edytuj terminy</button>}
    </header>
    {vehicle.archived && <p>Pojazd jest w archiwum. Dokumenty są tylko do odczytu.</p>}
    {loadError && <p className="form-error" role="alert">Nie udało się odświeżyć listy. Widoczne są ostatnio pobrane dane.</p>}
    {draft && <form aria-label="Terminy dokumentów" aria-busy={busy === "dates"} onSubmit={saveDates}>
      <div className="vehicle-card-fields">
        {sections.map(({ field, term }) => <div key={field}>
          <span aria-hidden="true">{term}</span>
          <DatePicker id={`${id}-${field}`} label={term} value={draft.values[field]} disabled={!!busy} allowClear
            onChange={value => setDraft(current => current && { ...current, values: { ...current.values, [field]: value } })} />
        </div>)}
      </div>
      {alert("dates")}
      <div className="vehicle-card-actions">
        {conflict && <button type="button" className="button button-secondary" disabled={!!busy} onClick={() => void readLatest()}>Wczytaj aktualne dane</button>}
        <button className="button button-primary" disabled={!changed || !!busy || conflict}>{busy === "dates" ? "Zapisywanie…" : "Zapisz terminy"}</button>
        <button type="button" className="button button-secondary" disabled={!!busy}
          onClick={() => { setDraft(null); setConflict(false); setError(null); }}>Anuluj</button>
      </div>
    </form>}
    <div className="document-grid">
      {sections.map(({ kind, title, field, term }) => {
        const items = data.items.filter(item => item.kind === kind);
        const state = termState(data[field], today);
        const full = items.length >= data.limits.max_files_per_kind;
        return <details className="document-card" key={kind}>
          <summary>
            <span className={state === "overdue" ? "document-overdue" : undefined}>
              {term}: <strong>{state === "missing" ? "Brak danych" : displayCalendarDate(data[field]!)}</strong>
              {state === "overdue" && " — termin minął"}
            </span>
            <span className="document-count">Skany ({items.length})</span>
            <ChevronDown size={16} aria-hidden="true" />
          </summary>
          <div className="document-body">
            {items.length ? <ul className="document-list" aria-label={`Skany: ${title}`}>
              {items.map(item => {
                const confirming = pending?.item.id === item.id ? pending : null;
                return <li key={item.id}>
                  <div><strong>{item.name}</strong>
                    <span>{documentTypeLabel(item.mime_type)} · {formatFileSize(item.size_bytes)} · {documentStatus(item)}</span></div>
                  {confirming ? <div role="group" aria-label="Potwierdzenie" className="document-confirm">
                    <p>{confirming.type === "delete"
                      ? `Usunąć plik „${item.name}”? Tej operacji nie można cofnąć.`
                      : `Zastąpić „${item.name}” plikiem „${confirming.file.name}”?`}</p>
                    <div className="vehicle-card-actions">
                      <button type="button" className="button button-primary" disabled={!!busy} autoFocus
                        onClick={() => void (confirming.type === "delete" ? remove(item) : send(kind, confirming.file, item))}>
                        {busy ? "Trwa zapis…" : confirming.type === "delete" ? "Usuń plik" : "Zastąp plik"}</button>
                      <button type="button" className="button button-secondary" disabled={!!busy} onClick={() => setPending(null)}>Anuluj</button>
                    </div>
                  </div> : <div className="document-actions">
                    {item.available && <button type="button" className="icon-button" disabled={!!busy} title="Pobierz"
                      aria-label={`Pobierz: ${item.name}`} onClick={() => void download(item)}><Download size={17} aria-hidden="true" /></button>}
                    {editable && <>
                      <label className="icon-button document-file" title="Zastąp"><RefreshCw size={17} aria-hidden="true" />
                        <input type="file" accept={documentAccept} aria-label={`Zastąp: ${item.name}`} disabled={!!busy}
                          onChange={event => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ""; choose(kind, file, item); }} /></label>
                      <button type="button" className="icon-button" disabled={!!busy} title="Usuń" aria-label={`Usuń: ${item.name}`}
                        onClick={() => { setError(null); setNotice(""); setPending({ type: "delete", item }); }}><Trash2 size={17} aria-hidden="true" /></button>
                    </>}
                  </div>}
                </li>;
              })}
            </ul> : <p>Brak skanów.</p>}
            {editable && <>
              <label className="button button-secondary document-file" aria-disabled={full || !!busy || undefined}>
                <Upload size={16} aria-hidden="true" />
                {busy === `upload-${kind}` ? "Wysyłanie…" : "Dodaj skan"}
                <input type="file" accept={documentAccept} aria-label={`Dodaj skan: ${title}`} disabled={full || !!busy}
                  onChange={event => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ""; choose(kind, file); }} />
              </label>
              <small>PDF, JPG lub PNG, do {formatFileSize(data.limits.max_file_bytes)}. Pliki: {items.length} z {data.limits.max_files_per_kind}.</small>
            </>}
            {busy === `upload-${kind}` && <p role="status">Wysyłanie pliku…</p>}
            {alert(kind)}
          </div>
        </details>;
      })}
    </div>
    {notice && <p role="status">{notice}</p>}
  </div>;
}
