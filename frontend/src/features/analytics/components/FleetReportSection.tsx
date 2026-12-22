import { useEffect, useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { api } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import { DatePicker } from "../../../shared/components/DatePicker";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { ListPagination } from "../../../shared/components/ListPagination";
import { DriverPicker, type DriverSelection } from "../../drivers/components/DriverPicker";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { warsawDay } from "../../trips/model/trip-day";
import {
  buildFleetReportCsvUrl,
  buildFleetReportQuery,
  formatReportDistance,
  formatReportDuration,
  type FleetReportOrder,
  type FleetReportResponse,
  type FleetReportSort,
} from "../model/fleet-report";

type VehicleSelection = { id: string; name: string };

export function FleetReportSection() {
  const today = warsawDay();
  const [fromDay, setFromDay] = useState(`${today.slice(0, 7)}-01`);
  const [through, setThrough] = useState(today);
  const [vehicle, setVehicle] = useState<VehicleSelection | null>(null);
  const [driver, setDriver] = useState<DriverSelection | null>(null);
  const [sort, setSort] = useState<FleetReportSort>("distance_km");
  const [order, setOrder] = useState<FleetReportOrder>("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [data, setData] = useState<FleetReportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const qs = buildFleetReportQuery({
      fromDay,
      through,
      vehicleId: vehicle?.id,
      driverId: driver?.id,
      sort,
      order,
      page,
      pageSize,
    });
    setLoading(true);
    setError("");
    api<FleetReportResponse>(`/analytics/reports/fleet?${qs}`, { signal: controller.signal })
      .then(result => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch(err => {
        if (!controller.signal.aborted) {
          setData(null);
          setError(withErrorReference("Nie można pobrać raportu floty. Sprawdź zakres do 93 dni.", err));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [fromDay, through, vehicle, driver, sort, order, page, pageSize, retry]);

  const csvUrl = buildFleetReportCsvUrl({
    fromDay,
    through,
    vehicleId: vehicle?.id,
    driverId: driver?.id,
    sort,
    order,
  });

  return (
    <section aria-label="Raport floty i eksport CSV" className="fleet-report-section widget">
      <header className="usage-heading">
        <h2>Raport floty (zakres dat i eksport CSV)</h2>
        <a
          href={csvUrl}
          download={`raport-floty-${fromDay}_${through}.csv`}
          className="button button-primary"
          aria-disabled={loading || !!error}
        >
          <Download size={16} aria-hidden="true" /> Eksportuj CSV
        </a>
      </header>

      <div className="usage-filter-grid">
        <div className="usage-dates">
          <div>
            <span>Od dnia</span>
            <DatePicker
              label="Raport od dnia"
              value={fromDay}
              maxDate={through}
              required
              onChange={day => {
                if (day && day !== fromDay) {
                  setPage(1);
                  setFromDay(day);
                }
              }}
            />
          </div>
          <div>
            <span>Do dnia</span>
            <DatePicker
              label="Raport do dnia"
              value={through}
              minDate={fromDay}
              maxDate={today}
              required
              onChange={day => {
                if (day && day !== through) {
                  setPage(1);
                  setThrough(day);
                }
              }}
            />
          </div>
        </div>

        <div className="usage-vehicle-add">
          <VehiclePicker
            compact
            selected={vehicle}
            onSelect={next => {
              setPage(1);
              setVehicle(next);
            }}
            disabled={false}
            legend="Filtr pojazdu"
          />
          {vehicle && (
            <button
              type="button"
              className="button button-secondary"
              onClick={() => {
                setPage(1);
                setVehicle(null);
              }}
            >
              Wszystkie pojazdy
            </button>
          )}
        </div>

        <div>
          <DriverPicker
            label="Filtr kierowcy"
            selected={driver}
            onSelect={next => {
              setPage(1);
              setDriver(next);
            }}
            disabled={false}
            emptyLabel="Wszyscy kierowcy"
          />
        </div>
      </div>

      <div className="usage-dates">
        <label>
          Sortowanie{" "}
          <select
            aria-label="Sortuj raport floty"
            value={sort}
            onChange={event => {
              setPage(1);
              setSort(event.target.value as FleetReportSort);
            }}
          >
            <option value="distance_km">Dystans [km]</option>
            <option value="trip_count">Liczba przejazdów</option>
            <option value="driving_seconds">Czas jazdy</option>
            <option value="stop_seconds">Czas postoju</option>
            <option value="active_days">Dni z przejazdem</option>
            <option value="vehicle_name">Nazwa pojazdu</option>
          </select>
        </label>
        <label>
          Kierunek{" "}
          <select
            aria-label="Kierunek sortowania raportu"
            value={order}
            onChange={event => {
              setPage(1);
              setOrder(event.target.value as FleetReportOrder);
            }}
          >
            <option value="desc">Malejąco</option>
            <option value="asc">Rosnąco</option>
          </select>
        </label>
      </div>

      {error ? (
        <FeedbackMessage tone="error" className="workspace-message">
          <p><ErrorText message={error} /></p>
          <button type="button" className="button button-secondary" onClick={() => setRetry(v => v + 1)}>
            Ponów odczyt
          </button>
        </FeedbackMessage>
      ) : loading && !data ? (
        <FeedbackMessage tone="info" className="workspace-message">Pobieranie raportu floty…</FeedbackMessage>
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={FileSpreadsheet}
          title="Brak danych w wybranym zakresie"
          description="Zmień okres lub filtry pojazdu i kierowcy, aby wygenerować raport."
        />
      ) : (
        <>
          <dl className="usage-metrics">
            <div><dt>Pojazdy w raporcie</dt><dd>{data.summary.total_vehicles}</dd></div>
            <div><dt>Łączny dystans</dt><dd>{formatReportDistance(data.summary.distance_km)}</dd></div>
            <div><dt>Przejazdy</dt><dd>{data.summary.trip_count}</dd></div>
            <div><dt>Czas jazdy</dt><dd>{formatReportDuration(data.summary.driving_seconds)}</dd></div>
          </dl>

          <div className="usage-table-wrap" role="region" tabIndex={0} aria-label="Tabela raportu floty">
            <table>
              <thead>
                <tr>
                  <th scope="col">Pojazd</th>
                  <th scope="col">Rejestracja</th>
                  <th scope="col">Dystans [km]</th>
                  <th scope="col">Przejazdy</th>
                  <th scope="col">Czas jazdy</th>
                  <th scope="col">Czas postoju</th>
                  <th scope="col">Dni z przejazdem</th>
                  <th scope="col">Kierowcy</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map(item => (
                  <tr key={item.vehicle_id}>
                    <th scope="row">{item.vehicle_name}</th>
                    <td data-label="Rejestracja">{item.license_plate ?? "—"}</td>
                    <td data-label="Dystans [km]">{formatReportDistance(item.distance_km)}</td>
                    <td data-label="Przejazdy">
                      {item.trip_count}
                      {item.missing_distance > 0 && ` (bez dystansu: ${item.missing_distance})`}
                    </td>
                    <td data-label="Czas jazdy">{formatReportDuration(item.driving_seconds)}</td>
                    <td data-label="Czas postoju">{formatReportDuration(item.stop_seconds)}</td>
                    <td data-label="Dni z przejazdem">{item.active_days}</td>
                    <td data-label="Kierowcy">{item.drivers.length ? item.drivers.join(", ") : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ListPagination
            page={data.page}
            pageSize={data.page_size}
            total={data.total}
            label="raport floty"
            onPage={setPage}
            onPageSize={next => {
              setPage(1);
              setPageSize(next);
            }}
          />
        </>
      )}
    </section>
  );
}
