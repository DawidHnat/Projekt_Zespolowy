import { useEffect, useState } from "react";
import { ArrowRight, Route } from "lucide-react";
import { api } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import type { LatestTripList } from "../../../shared/api/generated/contracts";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { ListPagination } from "../../../shared/components/ListPagination";
import { pageWindow } from "../../../shared/components/pagination-model";
import { WidgetFrame } from "../../../shared/components/WidgetFrame";
import { vehicleLabel } from "../../fleet/model/vehicle-label";
import { formatDistance, rowDay } from "../model/mileage-row";

const clock = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", timeStyle: "short" });

export function TripsWidget() {
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [data, setData] = useState<LatestTripList | null>(null);
  const [failed, setFailed] = useState("");
  const [retry, setRetry] = useState(0);
  const pending = data !== null && (page !== data.page || size !== data.page_size);

  useEffect(() => {
    const controller = new AbortController();
    setFailed("");
    api<LatestTripList>(`/trips/latest?page=${page}&page_size=${size}`, { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return;
        const current = pageWindow(page, size, result.total).page;
        if (page !== current) setPage(current);
        else setData(result);
      })
      .catch(err => {
        if (controller.signal.aborted) return;
        setData(null);
        setFailed(withErrorReference("Nie można pobrać przejazdów.", err));
      });
    return () => controller.abort();
  }, [page, size, retry]);

  return (
    <WidgetFrame title="Ostatnie przejazdy" icon={Route} className="trips-widget" badge="Po jednym na pojazd">
      {failed ? (
        <FeedbackMessage tone="error">
          <p><ErrorText message={failed} /></p>
          <button className="button button-secondary" onClick={() => setRetry(value => value + 1)}>Spróbuj ponownie</button>
        </FeedbackMessage>
      ) : !data ? <FeedbackMessage tone="info">Pobieranie przejazdów…</FeedbackMessage> : <>
        {data.items.length ? (
          <ul key={`${data.page}-${data.page_size}`} className="latest-trips"
            aria-label="Ostatnie zapisane przejazdy" aria-busy={pending} tabIndex={0}>
            {data.items.map(trip => {
              const vehicle = vehicleLabel(trip);
              return <li key={trip.vehicle_id}>
                <span className="latest-vehicle"><strong>{vehicle.primary}</strong><small>{vehicle.secondary}</small></span>
                <time dateTime={trip.start_at}>
                  {rowDay(trip.start_at)?.date}
                  {trip.start_time_known && <small>{clock.format(new Date(trip.start_at))}</small>}
                </time>
                <span className="latest-route">
                  <span>{trip.start_address || "Brak adresu początkowego"}</span>
                  <ArrowRight size={15} aria-label="do" />
                  <span>{trip.end_address || "Brak adresu końcowego"}</span>
                </span>
                <strong className="latest-distance">{formatDistance(trip.distance_km)}</strong>
              </li>;
            })}
          </ul>
        ) : <EmptyState icon={Route} title="Brak tras do wyświetlenia" description="Aktywne pojazdy nie mają jeszcze zapisanych przejazdów." />}
        <ListPagination label="Ostatnie przejazdy" loading={pending} requestedPageSize={size}
          page={data.page} pageSize={data.page_size} total={data.total}
          onPage={setPage} onPageSize={value => { setSize(value); setPage(1); }} />
      </>}
    </WidgetFrame>
  );
}
