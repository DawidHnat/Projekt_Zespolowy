import { useEffect, useState } from "react";
import { Users } from "lucide-react";
import { api } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import type { VehicleAssignmentHistory } from "../../../shared/api/generated/contracts";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { ListPagination } from "../../../shared/components/ListPagination";
import type { Vehicle } from "../model/types";

type Scope = "all" | "current" | "history";

const time = (value: string | null) =>
  value
    ? new Intl.DateTimeFormat("pl-PL", {
        timeZone: "Europe/Warsaw",
        dateStyle: "short",
        timeStyle: "short",
      }).format(new Date(value))
    : "Nieznana data";

function query(vehicleId: string, scope: Scope, page: number, pageSize: number) {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (scope !== "all") params.set("active", String(scope === "current"));
  return `/fleet/vehicles/${encodeURIComponent(vehicleId)}/assignments?${params}`;
}

/** SCRUM-59/88: the vehicle card leads to its current and ended driver assignments. */
export function VehicleDriverHistory({ vehicle }: { vehicle: Vehicle }) {
  const [scope, setScope] = useState<Scope>("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // The result remembers its query, so another vehicle or filter never shows old rows.
  const [result, setResult] = useState<{ path: string; data: VehicleAssignmentHistory } | null>(null);
  const path = query(vehicle.id, scope, page, pageSize);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api<VehicleAssignmentHistory>(path, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setResult({ path, data });
      })
      .catch((failure) => {
        if (!controller.signal.aborted)
          setError(withErrorReference("Nie można pobrać historii kierowców tego pojazdu.", failure));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [path, revision]);

  const data = !error && result?.path === path ? result.data : null;

  return (
    <div className="vehicle-driver-history" aria-busy={loading}>
      <div className="driver-actions">
        <h3>Kierowcy pojazdu</h3>
        <label>
          Stan przypisań
          <select
            aria-label="Stan przypisań pojazdu"
            value={scope}
            onChange={(event) => {
              setScope(event.target.value as Scope);
              setPage(1);
            }}
          >
            <option value="all">Wszystkie</option>
            <option value="current">Bieżące</option>
            <option value="history">Zakończone</option>
          </select>
        </label>
        <button
          type="button"
          className="button button-secondary"
          disabled={loading}
          onClick={() => setRevision((value) => value + 1)}
        >
          Odśwież kierowców
        </button>
      </div>
      {vehicle.archived && (
        <p>
          Pojazd jest w archiwum. Archiwizacja zakończyła jego przypisania; przywrócenie nie
          wznawia ich automatycznie.
        </p>
      )}
      {loading && <p role="status">Pobieranie historii kierowców…</p>}
      {error && (
        <div role="alert">
          <p><ErrorText message={error} /></p>
          <button
            type="button"
            className="button button-secondary"
            onClick={() => setRevision((value) => value + 1)}
          >
            Ponów odczyt kierowców
          </button>
        </div>
      )}
      {data && (
        <>
          {data.items.length === 0 ? (
            <EmptyState
              icon={Users}
              title={scope === "current" ? "Brak bieżącego kierowcy" : "Brak przypisań w tym widoku"}
              description="Kierowców przypisujesz w kartotece kierowców."
            />
          ) : (
            <ul className="driver-assignment-list" aria-label="Przypisania kierowców pojazdu">
              {data.items.map((item) => (
                <li key={item.id}>
                  <strong>{item.driver.display_name}</strong>
                  <span>
                    {item.active ? "Bieżące" : "Zakończone"}
                    {!item.driver.active ? " · Kierowca nieaktywny" : ""}
                  </span>
                  <span>
                    Od: {time(item.started_at)}
                    {!item.active ? ` · Do: ${time(item.ended_at)}` : ""}
                  </span>
                  {!item.start_known && <small>Początek starego przypisania nie jest znany.</small>}
                </li>
              ))}
            </ul>
          )}
          <ListPagination
            label="Przypisania kierowców pojazdu"
            page={page}
            pageSize={pageSize}
            total={data.total}
            loading={loading}
            onPage={setPage}
            onPageSize={(size) => {
              setPageSize(size);
              setPage(1);
            }}
          />
        </>
      )}
      <a className="button button-secondary" href="#drivers">Przejdź do kartoteki kierowców</a>
    </div>
  );
}
