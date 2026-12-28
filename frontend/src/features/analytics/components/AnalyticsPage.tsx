import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { BarChart3, Route, CalendarDays, Gauge, Fuel, Droplets, Wallet } from "lucide-react";
import { EmptyState } from "../../../shared/components/EmptyState";
import { useEffect, useState } from "react";
import { api } from "../../../shared/api/client";
import type { UsagePeriod, VehicleUsage, FuelUsage } from "../../../shared/api/generated/contracts";
import { DatePicker } from "../../../shared/components/DatePicker";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { previousDay, warsawDay } from "../../trips/model/trip-day";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

type Selection = { id: string; name: string };
type Sort = "name" | "distance_km" | "trip_count" | "active_days";
const limit = 10;
const format = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });
const display = (value: number | null, unit = "") =>
  value === null ? "Brak danych" : `${format.format(value)}${unit}`;

const money = new Intl.NumberFormat("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 3 });

function FuelExpenses({ fuel }: { fuel: FuelUsage | null }) {
  if (!fuel) return <>Brak danych</>;
  return <span className="usage-expenses">
    {fuel.expenses.map(({ currency, basis, amount }) =>
      <span key={currency + basis}>
        {money.format(Number(amount))} {currency} <small>{basis === "gross" ? "brutto" : "podstawa nieznana"}</small>
      </span>)}
  </span>;
}

function sortedUsage(items: VehicleUsage[], sort: Sort) {
  return [...items].sort((left, right) => {
    if (sort !== "name") {
      const a = left[sort] ?? -1;
      const b = right[sort] ?? -1;
      if (a !== b) return b - a;
    }
    return left.name.localeCompare(right.name, "pl");
  });
}

export function AnalyticsPage() {
  const today = warsawDay();
  const [from, setFrom] = useState(`${today.slice(0, 7)}-01`);
  const [through, setThrough] = useState(today);
  const [choice, setChoice] = useState<Selection | null>(null);
  const [vehicles, setVehicles] = useState<Selection[]>([]);
  const [data, setData] = useState<UsagePeriod | null>(null);
  const [sort, setSort] = useState<Sort>("distance_km");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!vehicles.length) return;
    const controller = new AbortController();
    const query = new URLSearchParams({ from_day: from, through });
    for (const vehicle of vehicles) query.append("vehicle_ids", vehicle.id);
    setData(null);
    setError("");
    api<UsagePeriod>(`/analytics/usage?${query}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setData(result); })
      .catch(err => { if (!controller.signal.aborted) setError(withErrorReference("Nie można pobrać porównania. Sprawdź zakres do 93 dni.", err)); });
    return () => controller.abort();
  }, [from, through, vehicles, retry]);

  const canAdd = choice && vehicles.length < limit && !vehicles.some(vehicle => vehicle.id === choice.id);

  const metric = sort === "name" ? "distance_km" : sort;
  const maximum = Math.max(0, ...(data?.items.map(item => item[metric] ?? 0) ?? []));

  return <div className="usage-page">
    <div className="usage-controls widget">
      <header className="usage-heading">
        <h2>Porównaj pojazdy</h2>
        <span>Wybrano {vehicles.length} z {limit}</span>
      </header>
      <div className="usage-filter-grid"><div className="usage-vehicle-add">
      <VehiclePicker compact selected={choice} onSelect={setChoice} disabled={vehicles.length >= limit}
        legend="Pojazdy do porównania" />
      <button type="button" className="button button-primary" disabled={!canAdd}
        onClick={() => {
          if (choice && canAdd) { setData(null); setVehicles(existing => [...existing, choice]); setChoice(null); }
        }}>Dodaj do porównania</button>
      </div>
      <div className="usage-dates">
        <div><span>Od dnia</span><DatePicker label="Od dnia" value={from} maxDate={through} required
          onChange={day => { if (day && day !== from) { setData(null); setFrom(day); } }} /></div>
        <div><span>Do dnia</span><DatePicker label="Do dnia" value={through} minDate={from} maxDate={today} required
          onChange={day => { if (day && day !== through) { setData(null); setThrough(day); } }} /></div>
        <button type="button" className="button button-secondary" onClick={() => {
          const day = previousDay(today);
          if (from === day && through === day) return;
          setData(null); setFrom(day); setThrough(day);
        }}>Wczoraj</button>
      </div>
      </div>
      {vehicles.length > 0 && <ul aria-label="Wybrane pojazdy" className="usage-selection">
        {vehicles.map(vehicle => <li key={vehicle.id}>
          <button type="button" className="button button-secondary"
            aria-label={`Usuń z porównania: ${vehicle.name}`}
            onClick={() => { setData(null); setVehicles(items => items.filter(item => item.id !== vehicle.id)); }}>
            {vehicle.name} ×
          </button>
        </li>)}
      </ul>}
    </div>

    {!vehicles.length ? <section className="widget usage-empty"><EmptyState icon={BarChart3} title="Zacznij od wyboru pojazdów" description="Dodaj pojazd, aby zobaczyć wykorzystanie w okresie." /></section> : error ? (
      <FeedbackMessage tone="error" className="workspace-message">
        <p><ErrorText message={error} /></p>
        <button type="button" className="button button-secondary" onClick={() => setRetry(value => value + 1)}>
          Ponów odczyt
        </button>
      </FeedbackMessage>
    ) : !data ? <FeedbackMessage tone="info" className="workspace-message">Pobieranie porównania…</FeedbackMessage> : (
      <section aria-label="Wykorzystanie pojazdów" className="usage-results widget">
        <dl className="usage-metrics">
          <div><dt><Gauge size={17} aria-hidden="true" /> Zapisany dystans</dt><dd>{display(data.summary.distance_km, " km")}</dd></div>
          <div><dt><Route size={17} aria-hidden="true" /> Zapisane przejazdy</dt><dd>{display(data.summary.trip_count)}</dd></div>
          <div><dt><CalendarDays size={17} aria-hidden="true" /> Dni z przejazdem</dt><dd>{display(data.summary.active_days)}</dd></div>
        </dl>
        <dl className="usage-metrics usage-fuel">
          <div><dt><Fuel size={17} aria-hidden="true" /> Tankowania</dt>
            <dd>{display(data.summary.fuel?.refuelings ?? null)}</dd></div>
          <div><dt><Droplets size={17} aria-hidden="true" /> Zakupione paliwo</dt>
            <dd>{data.summary.fuel ? display(Number(data.summary.fuel.litres), " l") : "Brak danych"}</dd></div>
          <div><dt><Wallet size={17} aria-hidden="true" /> Wydatki na paliwo</dt>
            <dd><FuelExpenses fuel={data.summary.fuel} /></dd></div>
        </dl>
        <div className="usage-comparison">
          <div>
            {!data.summary.coverage_complete && <p>Pokrycie lub dystans części przejazdów są niepełne.</p>}
            {data.summary.fuel ? <p>Zakupy z raportów kart przypisanych w chwili tankowania.
              {data.summary.fuel.corrections > 0 && ` Uwzględnione korekty: ${data.summary.fuel.corrections}.`}</p>
              : <p>Brak zakupów paliwa przypisanych do wybranych pojazdów w tym okresie.</p>}
          </div>
          <label>Sortowanie <select aria-label="Sortuj porównanie" value={sort}
          onChange={event => setSort(event.target.value as Sort)}>
          <option value="distance_km">Dystans</option>
          <option value="trip_count">Przejazdy</option>
          <option value="active_days">Dni z przejazdem</option>
          <option value="name">Nazwa</option>
          </select></label>
        </div>
        <div className="usage-table-wrap" role="region" tabIndex={0} aria-label="Tabela wykorzystania">
          <table>
            <thead><tr><th scope="col">Pojazd</th><th scope="col">Dystans</th><th scope="col">Przejazdy</th>
              <th scope="col">Dni z przejazdem</th><th scope="col">Tankowania</th>
              <th scope="col">Paliwo</th><th scope="col">Wydatki na paliwo</th><th scope="col">Raporty</th></tr></thead>
            <tbody>{sortedUsage(data.items, sort).map(item => <tr key={item.vehicle_id}>
              <th scope="row">{item.name}</th>
              {(["distance_km", "trip_count", "active_days"] as const).map(key =>
                <td key={key} data-label={{ distance_km: "Dystans", trip_count: "Przejazdy", active_days: "Dni z przejazdem" }[key]}>
                  {key === metric && maximum > 0 && item[key] !== null && data.items.length > 1 &&
                    <span className="usage-share" aria-hidden="true"
                      style={{ background: `conic-gradient(var(--accent) ${100 * item[key] / maximum}%, var(--border) 0)` }} />}
                  {display(item[key], key === "distance_km" ? " km" : "")}
                </td>)}
              <td data-label="Tankowania">{display(item.fuel?.refuelings ?? null)}</td>
              <td data-label="Paliwo">{item.fuel ? display(Number(item.fuel.litres), " l") : "Brak danych"}</td>
              <td data-label="Wydatki na paliwo"><FuelExpenses fuel={item.fuel} />
                {!!item.fuel?.corrections && <small className="usage-corrections">Korekty: {item.fuel.corrections}</small>}
              </td>
              <td data-label="Raporty według dnia zakończenia">{item.coverage.state === "unavailable" ? "Brak raportów"
                : `${item.coverage.covered_days.length} z ${item.coverage.requested_days} dni`}
                {item.coverage.failed_days.length > 0 && ` · błędy: ${item.coverage.failed_days.length}`}
                {item.missing_distance > 0 && ` · bez dystansu: ${item.missing_distance}`}
              </td>
            </tr>)}</tbody>
          </table>
        </div>
        <details className="usage-definitions">
          <summary>Jak liczymy wskaźniki</summary>
          <dl>
            <div><dt>Zapisany dystans</dt><dd>Suma dystansu przejazdów rozpoczętych w okresie. Przejazd bez dystansu
              nie jest liczony jako 0 km — pokazujemy go jako „bez dystansu”.</dd></div>
            <div><dt>Zapisane przejazdy</dt><dd>Liczba przejazdów z historii WEBFLEET rozpoczętych w okresie;
              przejazdy wycofane przez źródło nie są liczone.</dd></div>
            <div><dt>Dni z przejazdem</dt><dd>Liczba dni kalendarzowych (Europe/Warsaw), w których rozpoczął się
              co najmniej jeden przejazd.</dd></div>
            <div><dt>Raporty</dt><dd>Dni, za które pobrano raport WEBFLEET (według dnia zakończenia przejazdu).
              Dzień bez raportu to brak danych, a nie brak jazdy; wtedy wskaźnik pokazuje „Brak danych”.</dd></div>
            <div><dt>Tankowania</dt><dd>Dodatnie zakupy paliwa tą samą kartą z tym samym czasem transakcji
              liczymy jako jedno tankowanie. Uwzględniamy datę zakupu w Polsce i przypisanie karty w tej chwili.</dd></div>
            <div><dt>Koszty i spalanie</dt><dd>Sumujemy litry i kwoty źródłowe za paliwo z uwzględnieniem korekt.
              Pomijamy AdBlue i pozostałe produkty. Waluty i podstawy kwot pokazujemy osobno.
              Zakupy nie mierzą spalania. Brak danych oznacza brak dopasowanych pozycji w imporcie.</dd></div>
          </dl>
        </details>
      </section>
    )}
  </div>;
}
