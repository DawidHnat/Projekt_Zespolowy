import { useEffect, useState } from "react";
import { FileSpreadsheet, RefreshCw } from "lucide-react";
import { api } from "../../../shared/api/client";
import type { TripFileHistory as History, TripFileHistoryVehicle } from "../../../shared/api/generated/contracts";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { withErrorReference } from "../../../shared/api/error-reference";
import { ErrorText } from "../../../shared/components/ErrorText";

export type ImportedSelection = { id: string; name: string; from: string; through: string };

export function TripFileHistory({ disabled, onSelect }: {
  disabled: boolean; onSelect: (value: ImportedSelection) => void;
}) {
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api<History>("/trips/file-imports", { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setHistory(value); })
      .catch(failure => { if (!controller.signal.aborted) setError(withErrorReference("Nie można sprawdzić historii z plików.", failure)); });
    return () => controller.abort();
  }, [revision]);
  const open = (v: TripFileHistoryVehicle) => onSelect({
    id: v.id, name: v.name, from: `${v.last_day.slice(0, 7)}-01`, through: v.last_day,
  });
  if (error) return <FeedbackMessage tone="error" className="workspace-message">
    <ErrorText message={error} /> <button className="button button-secondary" type="button"
      onClick={() => setRevision(n => n + 1)}><RefreshCw size={15} aria-hidden="true" /> Ponów</button>
  </FeedbackMessage>;
  if (!history?.total_trips) return null;
  const latest = history.suggested;
  const flagged = history.imports.reduce((n, batch) => n + (batch.summary.issues.NEGATIVE_DISTANCE ?? 0)
    + (batch.summary.issues.DISTANCE_REQUIRES_REVIEW ?? 0), 0);
  return <section className="widget trip-file-history" aria-label="Historia z raportów WEBFLEET">
    <header className="mileage-section-heading"><div>
      <h2><FileSpreadsheet size={19} aria-hidden="true" /> Historia z raportów WEBFLEET</h2>
      <p>{history.total_trips.toLocaleString("pl-PL")} zapisanych przejazdów · rok 2026</p>
    </div>{latest && <button className="button button-secondary" type="button" disabled={disabled}
      onClick={() => onSelect({ id: latest.vehicle_id, name: latest.vehicle_name,
        from: latest.from_day, through: latest.through })}>Pokaż ostatni dostępny okres</button>}</header>
    <label className="trip-file-vehicle">Pojazd z zaimportowaną historią
      <select value="" disabled={disabled} onChange={event => {
        const chosen = history.vehicles.find(v => v.id === event.target.value);
        if (chosen) open(chosen);
      }}><option value="" disabled>Wybierz pojazd i jego ostatni miesiąc</option>
        {history.vehicles.map(v => <option key={v.id} value={v.id}>
          {v.name}{v.archived ? " · archiwalny" : ""} · {v.trips} przejazdów
        </option>)}
      </select>
    </label>
    <p className="mileage-help">Dystanse nieprawidłowe pozostają nieznane i nie zwiększają sumy kilometrów.
      {flagged > 0 && ` W ostatnich partiach oznaczono do sprawdzenia: ${flagged}.`}
      {" "}Pliki nie zawierają śladu GPS ani pełnego raportu postojów.</p>
  </section>;
}
