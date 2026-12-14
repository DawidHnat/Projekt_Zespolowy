import { useEffect, useRef, useState } from "react";
import { FileUp } from "lucide-react";
import type { TripFileUploadPlan, TripFileUploadResult } from "../../../shared/api/generated/contracts";
import { api } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import "./trip-import.css";

type Omission = { file: number; row: number };
type Selection = { id: string; name: string };
type Plan = TripFileUploadPlan;
const issues: Record<string, string> = {
  AMBIGUOUS_TRIP_OVERLAP: "Nakładające się przejazdy — sprawdź raport",
  EXISTING_TRIP_CONFLICT: "Różnica względem zapisanej historii",
  OVERLAP_CONFLICT: "Powtórzony przejazd ma inne dane",
  FORMULA_NOT_ALLOWED: "Wiersz zawiera formułę",
  INVALID_TIME: "Niepoprawny czas",
  INVALID_DATE: "Niepoprawna data",
};

async function encode(file: File) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const chunks: string[] = [];
  for (let offset = 0; offset < bytes.length; offset += 16384)
    chunks.push(String.fromCharCode(...bytes.subarray(offset, offset + 16384)));
  return btoa(chunks.join(""));
}

export function TripFileImport({ disabled, onImported }: { disabled: boolean; onImported: () => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [mapping, setMapping] = useState<Record<string, Selection>>({});
  const [omitted, setOmitted] = useState<Omission[]>([]);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [reviewed, setReviewed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const send = async (save: boolean) => {
    if (busy || disabled || !files.length || (save && (!reviewed || !plan?.can_commit))) return;
    const request = new AbortController(); controller.current = request;
    setBusy(true); setError(""); setNotice("");
    try {
      const contents = await Promise.all(files.map(encode));
      if (request.signal.aborted) return;
      const body = JSON.stringify({ files: contents, mapping: Object.fromEntries(Object.entries(mapping).map(([label, value]) => [label, value.id])), omitted,
        ...(save ? { expected_plan: plan!.plan_sha256 } : {}) });
      if (save) {
        const result = await api<TripFileUploadResult>("/trips/file-imports/commit", { method: "POST", body, signal: request.signal });
        if (request.signal.aborted) return;
        setNotice(result.already_imported ? "Ta partia była już zaimportowana. Nie utworzono duplikatów." : `Import zakończony. Nowe przejazdy: ${result.new_trips}. Wcześniej zapisane: ${result.existing_trips}. Pominięte na Twoje polecenie: ${result.omitted_rows}.`);
        setFiles([]); setPlan(null); setMapping({}); setOmitted([]); setReviewed(false);
        if (input.current) input.current.value = "";
        onImported();
      } else {
        const result = await api<Plan>("/trips/file-imports/preview", { method: "POST", body, signal: request.signal });
        if (!request.signal.aborted) { setPlan(result); setReviewed(true); }
      }
    } catch (failure) {
      if (!request.signal.aborted) {
        setError(withErrorReference(save ? "Nie udało się potwierdzić importu. Przygotuj podgląd ponownie; powtórzenie nie tworzy duplikatów." : "Nie można odczytać raportu. Wybierz eksport tras WEBFLEET XLSX z 2026 roku i sprawdź limity plików.", failure));
        setReviewed(false);
      }
    } finally { if (!request.signal.aborted) setBusy(false); }
  };
  return <details className="widget trip-import">
    <summary><FileUp size={19} aria-hidden="true" /> Importuj przejazdy z XLSX</summary>
    <div className="trip-import-body">
      <p>Wybierz raporty tras WEBFLEET z 2026 roku. Najpierw sprawdź podgląd i dopasowanie pojazdów, potem zatwierdź zapis. Istniejące cele, opisy i kierowcy pozostaną zachowane.</p>
      {disabled && <FeedbackMessage tone="info">Zapisz lub anuluj edycję przejazdu, aby rozpocząć import.</FeedbackMessage>}
      <label className="trip-import-files">Raporty XLSX
        <input ref={input} type="file" accept=".xlsx" multiple disabled={busy || disabled} onChange={event => {
          const chosen = Array.from(event.target.files ?? []);
          setPlan(null); setReviewed(false); setMapping({}); setOmitted([]); setNotice("");
          if (chosen.length > 20 || chosen.some(file => !file.name.toLowerCase().endsWith(".xlsx") || file.size > 5_000_000) || chosen.reduce((sum, file) => sum + file.size, 0) > 20_000_000) {
            setFiles([]); setError("Wybierz do 20 plików XLSX: do 5 MB każdy i do 20 MB łącznie."); event.target.value = "";
          } else { setFiles(chosen); setError(""); }
        }} />
        <small>Do 20 plików, 5 MB na plik i 20 MB łącznie. Braki dystansu pozostają brakami; raport nie dostarcza śladu GPS.</small>
      </label>
      {files.length > 0 && <ol className="trip-import-file-list">{files.map((file, index) => <li key={index}>{file.name}</li>)}</ol>}
      <button type="button" className="button button-secondary" disabled={busy || disabled || !files.length} onClick={() => void send(false)}>Przygotuj podgląd</button>
      {busy && <p role="status">Przetwarzanie raportów…</p>}
      {error && <FeedbackMessage tone="error"><ErrorText message={error} /></FeedbackMessage>}
      {notice && <FeedbackMessage tone="success">{notice}</FeedbackMessage>}
      {plan && <section aria-label="Podgląd importu tras" className="trip-import-plan">
        <h3>Podgląd importu</h3>
        <dl className="trip-import-totals">
          <div><dt>Wiersze źródłowe</dt><dd>{plan.summary.input_rows}</dd></div>
          <div><dt>Nowe przejazdy</dt><dd>{plan.summary.new_trips}</dd></div>
          <div><dt>Już zapisane</dt><dd>{plan.summary.existing_trips}</dd></div>
          <div><dt>Poza 2026 rokiem</dt><dd>{plan.summary.outside_year}</dd></div>
          <div><dt>Pominięte świadomie</dt><dd>{plan.omitted_rows}</dd></div>
        </dl>
        <p>Brak dystansu: {plan.summary.issues.MISSING_DISTANCE ?? 0}. Ujemny dystans: {plan.summary.issues.NEGATIVE_DISTANCE ?? 0}. Dystans wymagający weryfikacji: {plan.summary.issues.DISTANCE_REQUIRES_REVIEW ?? 0}. Nieprawidłowe dystanse nie zwiększają sumy kilometrów.</p>
        {plan.vehicles.map(group => <details key={group.label} className="trip-import-match" open={!group.vehicle_id}>
          <summary>{group.label} · {group.vehicle_id ? "Dopasowano — sprawdź lub zmień" : "Wskaż pojazd"}</summary>
          <VehiclePicker compact legend={`Dopasowanie: ${group.label}`} searchLabel={`Szukaj dopasowania: ${group.label}`} paginationLabel={`Dopasowanie ${group.label}`}
            selected={mapping[group.label] ?? (group.candidates.find(v => v.id === group.vehicle_id) ?? null)} disabled={busy || disabled}
            onSelect={value => { setMapping(current => ({ ...current, [group.label]: value })); setReviewed(false); }} />
        </details>)}
        {plan.errors.length > 0 && <div><h4>Wiersze wymagające sprawdzenia</h4>
          <p>Możesz poprawić raport albo świadomie pominąć wskazane wiersze. Po zmianie przygotuj podgląd ponownie.</p>
          <ul className="trip-import-issues">{plan.errors.map((issue, index) => <li key={`${issue.file}:${issue.row}:${index}`}>
            <label><input type="checkbox" disabled={busy || disabled} checked={omitted.some(r => r.file === issue.file && r.row === issue.row)} onChange={event => {
              setOmitted(current => event.target.checked ? [...current.filter(r => r.file !== issue.file || r.row !== issue.row), { file: issue.file, row: issue.row }] : current.filter(r => r.file !== issue.file || r.row !== issue.row)); setReviewed(false);
            }} /> Pomiń: plik {issue.file}, wiersz {issue.row} — {issues[issue.code] ?? "Niepoprawne lub niejednoznaczne dane"}</label>
          </li>)}</ul>
          <p>Pokazano do 200 problemów. Kolejny podgląd uwzględni wybrane pominięcia.</p>
        </div>}
        {!reviewed && <FeedbackMessage tone="info">Zmieniono ustawienia. Przygotuj nowy podgląd przed zapisem.</FeedbackMessage>}
        {reviewed && !plan.can_commit && <FeedbackMessage tone="warning">Rozstrzygnij dopasowania i błędne wiersze, aby zapisać tę partię.</FeedbackMessage>}
        <button type="button" className="button button-primary" disabled={busy || disabled || !reviewed || !plan.can_commit} onClick={() => void send(true)}>Zatwierdź import przejazdów</button>
      </section>}
    </div>
  </details>;
}
