import { useFleet } from "../model/FleetProvider";
import { updateTime } from "../model/types";
import { ErrorText } from "../../../shared/components/ErrorText";
export function FleetNotice() {
  const f = useFleet();
  const lastSuccess = updateTime(f.list?.source.last_success_at ?? null);
  if (f.error)
    return (
      <div className="fleet-notice" role="alert">
        <span>
          <ErrorText message={f.error}>
            {f.list && ` Wyświetlamy ostatni poprawny odczyt: ${lastSuccess}.`}
          </ErrorText>
        </span>
        <button onClick={f.refresh}>Ponów</button>
      </div>
    );
  if (f.list?.source.status === "degraded")
    return (
      <p className="fleet-notice" role="status">
        WEBFLEET jest chwilowo niedostępny. Wyświetlamy ostatnie pomiary. Ostatni poprawny odczyt: {lastSuccess}.
      </p>
    );
  if (f.loading && f.list)
    return (
      <p className="fleet-update" role="status">
        Aktualizowanie widoku… Ostatnia synchronizacja: {lastSuccess}.
      </p>
    );
  return f.list ? (
    <p className="fleet-update" role="status">
      Ostatnia synchronizacja: {lastSuccess}.
      {f.list.items.some(vehicle => vehicle.is_stale) &&
        " Synchronizacja działa; przy pojazdach pokazujemy wiek ich ostatniej pozycji GPS."}
    </p>
  ) : null;
}
